"""Refined, native-style desktop console GUI for NetSwitcher."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Callable, Dict, List, Optional

import customtkinter as ctk
from PIL import Image

from .adapters import AdapterInfo, relaunch_as_admin
from .panels import Panels
from .desktop import other_instance
from .controller import (
    MODE_COMBINED,
    MODE_DEFAULT,
    MODE_ETHERNET,
    MODE_GAMING,
    MODE_WIFI,
    NetSwitcherController,
)
from .themes import THEMES, THEME_NAME_TO_KEY, ThemePalette, get_theme


def format_bytes(num_bytes: int) -> str:
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{value:.1f} TB"


def format_mbps(mbps: float) -> str:
    if mbps >= 1000.0:
        return f"{mbps / 1000.0:.2f} Gbps"
    if mbps >= 100.0:
        return f"{mbps:.0f} Mbps"
    if mbps >= 10.0:
        return f"{mbps:.1f} Mbps"
    return f"{mbps:.2f} Mbps"


POLICY_DISPLAY_TO_KEY = {
    "Sticky by Host (Recommended)": "sticky_host",
    "Weighted Split": "weighted",
    "Round-Robin": "round_robin",
    "Adaptive": "adaptive",
}
POLICY_KEY_TO_DISPLAY = {v: k for k, v in POLICY_DISPLAY_TO_KEY.items()}

POLICY_HELP_TEXT = {
    "adaptive": "Adjusts new connections using measured speeds, delay, jitter, failed checks and active streams.",
    "sticky_host": (
        "Best for everyday use: keeps each website on one connection so your logins, "
        "shopping carts, and streams stay connected."
    ),
    "weighted": (
        "Divides new connections using the percentage slider below "
        "(for example, 70% cable / 30% Wi-Fi)."
    ),
    "round_robin": (
        "Alternates each new connection between Ethernet and Wi-Fi. "
        "Useful for multi-part downloads, though some websites may ask you to sign in again."
    ),
}

STRATEGY_HELP_TEXT = {
    "metric": (
        "Switches almost instantly by changing route priority while keeping "
        "your other connection quietly on standby."
    ),
    "strict": (
        "Turns off the unused network adapter completely so open apps are "
        "forced to reconnect on your chosen link."
    ),
}


class ModeOptionRow(ctk.CTkFrame):
    """Restrained pro-desktop selectable mode row with subtle left accent indicator."""

    def __init__(
        self,
        parent,
        title: str,
        subtitle: str,
        command: Callable[[], None],
    ) -> None:
        super().__init__(parent, height=52, corner_radius=8, border_width=1, cursor="hand2")
        self.grid_propagate(False)
        self._command = command
        self._selected = False
        self._hovered = False
        self._enabled = True
        self._theme: ThemePalette = get_theme("graphite")
        self._accent_color: str = self._theme.accent
        self._last_render_key: Optional[tuple] = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure((0, 1), weight=1)

        self.indicator = ctk.CTkFrame(self, width=3, height=30, corner_radius=2, border_width=0)
        self.indicator.grid(row=0, column=0, rowspan=2, padx=(6, 8), pady=10, sticky="ns")

        self.title_lbl = ctk.CTkLabel(
            self,
            text=title,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            anchor="w",
        )
        self.title_lbl.grid(row=0, column=1, padx=(0, 8), pady=(6, 0), sticky="sw")

        self.sub_lbl = ctk.CTkLabel(
            self,
            text=subtitle,
            font=ctk.CTkFont(family="Segoe UI", size=10),
            anchor="w",
        )
        self.sub_lbl.grid(row=1, column=1, padx=(0, 8), pady=(0, 6), sticky="nw")

        self.dot_lbl = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=10), width=14)
        self.dot_lbl.grid(row=0, column=2, rowspan=2, padx=(0, 8))

        for widget in (self, self.indicator, self.title_lbl, self.sub_lbl, self.dot_lbl):
            widget.bind("<Button-1>", self._handle_click)
        self.bind("<Enter>", self._handle_enter)
        self.bind("<Leave>", self._handle_leave)

    def _handle_click(self, _event=None) -> None:
        if self._enabled:
            self._command()

    def _handle_enter(self, _event=None) -> None:
        if not self._enabled or self._hovered:
            return
        self._hovered = True
        self._refresh_visuals()

    def _handle_leave(self, event=None) -> None:
        if not self._hovered:
            return
        if event is not None:
            under = self.winfo_containing(event.x_root, event.y_root)
            cur = under
            while cur is not None:
                if cur == self:
                    return
                cur = getattr(cur, "master", None)
        self._hovered = False
        self._refresh_visuals()

    def set_enabled(self, enabled: bool) -> None:
        if self._enabled == enabled:
            return
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")

    def apply_state(self, theme: ThemePalette, selected: bool, accent_color: str) -> None:
        self._theme = theme
        self._selected = selected
        self._accent_color = accent_color
        self._refresh_visuals()

    def _refresh_visuals(self) -> None:
        render_key = (self._theme.key, self._selected, self._hovered, self._accent_color)
        if render_key == self._last_render_key:
            return
        self._last_render_key = render_key

        t = self._theme
        if self._selected:
            self.configure(fg_color=t.bg_selected, border_color=t.border_strong)
            self.indicator.configure(fg_color=self._accent_color)
            self.title_lbl.configure(text_color=t.text_primary)
            self.sub_lbl.configure(text_color=t.text_secondary)
            self.dot_lbl.configure(text="●", text_color=self._accent_color)
        elif self._hovered:
            self.configure(fg_color=t.bg_hover, border_color=t.border)
            self.indicator.configure(fg_color=t.border_strong)
            self.title_lbl.configure(text_color=t.text_primary)
            self.sub_lbl.configure(text_color=t.text_muted)
            self.dot_lbl.configure(text="")
        else:
            self.configure(fg_color="transparent", border_color=t.bg_sidebar)
            self.indicator.configure(fg_color="transparent")
            self.title_lbl.configure(text_color=t.text_secondary)
            self.sub_lbl.configure(text_color=t.text_muted)
            self.dot_lbl.configure(text="")


class SparklineCanvas(tk.Canvas):
    """Clean, understated live throughput area sparkline."""

    def __init__(self, parent, height: int = 82, **kwargs) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0, **kwargs)
        self._values: List[float] = [0.0] * 45
        self._line_color = "#5B9BFF"
        self._fill_color = "#18273F"
        self._grid_color = "#20242D"
        self._bg_color = "#121419"
        self._text_color = "#717C8E"
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_style(self, bg: str, line: str, fill: str, grid: str, text: str) -> None:
        self._bg_color = bg
        self._line_color = line
        self._fill_color = fill
        self._grid_color = grid
        self._text_color = text
        self.configure(bg=bg)
        self.redraw()

    def set_values(self, values: List[float]) -> None:
        new_vals = list(values) if values else [0.0, 0.0]
        if new_vals == self._values:
            return
        self._values = new_vals
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 120)
        h = max(self.winfo_height(), 60)
        pad_top = 14
        pad_bottom = 8
        plot_h = max(10, h - pad_top - pad_bottom)

        for frac in (0.25, 0.5, 0.75, 1.0):
            y = pad_top + plot_h * frac
            self.create_line(0, y, w, y, fill=self._grid_color, width=1, dash=(2, 4))

        vals = self._values
        if len(vals) < 2:
            return
        max_val = max(max(vals), 5.0)
        scale_top = max_val * 1.18

        step_x = w / float(len(vals) - 1)
        pts: List[float] = []
        for idx, v in enumerate(vals):
            x = idx * step_x
            ratio = min(1.0, max(0.0, v / scale_top))
            y = pad_top + plot_h * (1.0 - ratio)
            pts.extend([x, y])

        poly = [0.0, float(h - pad_bottom)] + pts + [float(w), float(h - pad_bottom)]
        self.create_polygon(poly, fill=self._fill_color, outline="")
        self.create_line(pts, fill=self._line_color, width=2, smooth=True)

        self.create_text(
            w - 8,
            4,
            text=f"max {format_mbps(scale_top)}",
            anchor="ne",
            fill=self._text_color,
            font=("Consolas", 8),
        )


class SignalFlowCanvas(tk.Canvas):
    """Restrained Ubiquiti/Tailscale-style live connection topology visualizer."""

    def __init__(self, parent, height: int = 110, **kwargs) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0, **kwargs)
        self._theme: ThemePalette = get_theme("graphite")
        self._mode: str = MODE_DEFAULT
        self._eth_up: bool = False
        self._wifi_up: bool = False
        self._eth_speed: str = "0 Mbps"
        self._wifi_speed: str = "0 Mbps"
        self._total_speed: str = "0 Mbps"
        self._phase: float = 0.0
        self._gaming_active_link: Optional[str] = None
        self._last_static_key: Optional[tuple] = None
        self._pulse_items: List[tuple] = []
        self.bind("<Configure>", lambda _e: self.redraw())

    def update_data(
        self,
        theme: ThemePalette,
        mode: str,
        eth_up: bool,
        wifi_up: bool,
        eth_speed: str,
        wifi_speed: str,
        total_speed: str,
        phase: float,
        gaming_active_link: Optional[str] = None,
    ) -> None:
        self._theme = theme
        self._mode = mode
        self._eth_up = eth_up
        self._wifi_up = wifi_up
        self._eth_speed = eth_speed
        self._wifi_speed = wifi_speed
        self._total_speed = total_speed
        self._phase = phase
        self._gaming_active_link = gaming_active_link

        static_key = (
            theme.key,
            mode,
            eth_up,
            wifi_up,
            eth_speed,
            wifi_speed,
            total_speed,
            gaming_active_link,
        )
        if static_key != self._last_static_key:
            self._last_static_key = static_key
            self.configure(bg=theme.bg_card)
            self.redraw()
        else:
            self._update_pulse_positions()

    def _draw_pill(self, x1: float, y1: float, x2: float, y2: float, fill: str, outline: str, width: float = 1.2) -> None:
        r = min((y2 - y1) / 2.0, 10.0)
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        self.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=width)

    @staticmethod
    def _bezier_point(p0, p1, p2, t: float) -> tuple[float, float]:
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        return x, y

    def _create_bezier_pulse(self, p0, p1, p2, color: str, offset: float) -> None:
        x, y = self._bezier_point(p0, p1, p2, (self._phase + offset) % 1.0)
        item = self.create_oval(x - 3.2, y - 3.2, x + 3.2, y + 3.2, fill=color, outline="")
        self._pulse_items.append(("bezier", item, p0, p1, p2, offset))

    def _create_line_pulse(self, x1: float, x2: float, y: float, color: str, offset: float) -> None:
        px = x1 + (x2 - x1) * ((self._phase + offset) % 1.0)
        item = self.create_oval(px - 3.2, y - 3.2, px + 3.2, y + 3.2, fill=color, outline="")
        self._pulse_items.append(("line", item, x1, x2, y, offset))

    def _update_pulse_positions(self) -> None:
        for entry in self._pulse_items:
            kind = entry[0]
            if kind == "bezier":
                _, item, p0, p1, p2, offset = entry
                x, y = self._bezier_point(p0, p1, p2, (self._phase + offset) % 1.0)
                self.coords(item, x - 3.2, y - 3.2, x + 3.2, y + 3.2)
            else:
                _, item, x1, x2, y, offset = entry
                px = x1 + (x2 - x1) * ((self._phase + offset) % 1.0)
                self.coords(item, px - 3.2, y - 3.2, px + 3.2, y + 3.2)

    def redraw(self) -> None:
        self.delete("all")
        self._pulse_items.clear()
        t = self._theme
        w = max(self.winfo_width(), 480)
        h = max(self.winfo_height(), 100)

        eth_active = self._eth_up and self._mode in (MODE_ETHERNET, MODE_COMBINED, MODE_DEFAULT, MODE_GAMING)
        wifi_active = self._wifi_up and self._mode in (MODE_WIFI, MODE_COMBINED, MODE_DEFAULT, MODE_GAMING)
        if self._mode == MODE_ETHERNET:
            wifi_active = False
        elif self._mode == MODE_WIFI:
            eth_active = False
        elif self._mode == MODE_GAMING:
            if self._gaming_active_link == "ethernet":
                wifi_active = False
            elif self._gaming_active_link == "wifi":
                eth_active = False

        left_x1, left_x2 = 14, 178
        eth_y = h * 0.28
        wifi_y = h * 0.72
        hub_x = w * 0.51
        hub_y = h * 0.50
        hub_half_w = 78
        out_x1, out_x2 = w - 186, w - 14

        e_p0, e_p1, e_p2 = (left_x2, eth_y), ((left_x2 + hub_x) * 0.54, eth_y), (hub_x - hub_half_w, hub_y)
        w_p0, w_p1, w_p2 = (left_x2, wifi_y), ((left_x2 + hub_x) * 0.54, wifi_y), (hub_x - hub_half_w, hub_y)

        self.create_line(
            e_p0[0], e_p0[1], e_p1[0], e_p1[1], e_p2[0], e_p2[1],
            smooth=True,
            fill=t.eth_color if eth_active else t.border,
            width=2.2 if eth_active else 1.2,
            dash=() if eth_active else (3, 4),
        )
        self.create_line(
            w_p0[0], w_p0[1], w_p1[0], w_p1[1], w_p2[0], w_p2[1],
            smooth=True,
            fill=t.wifi_color if wifi_active else t.border,
            width=2.2 if wifi_active else 1.2,
            dash=() if wifi_active else (3, 4),
        )

        out_active = eth_active or wifi_active
        out_color = (
            t.combined_color
            if self._mode == MODE_COMBINED
            else (t.eth_color if eth_active and not wifi_active else (t.wifi_color if wifi_active and not eth_active else t.accent))
        )
        self.create_line(
            hub_x + hub_half_w, hub_y, out_x1, hub_y,
            fill=out_color if out_active else t.border,
            width=2.2 if out_active else 1.2,
            dash=() if out_active else (3, 4),
        )

        if eth_active:
            self._create_bezier_pulse(e_p0, e_p1, e_p2, t.eth_color, 0.0)
            self._create_bezier_pulse(e_p0, e_p1, e_p2, t.eth_color, 0.5)
        if wifi_active:
            self._create_bezier_pulse(w_p0, w_p1, w_p2, t.wifi_color, 0.25)
            self._create_bezier_pulse(w_p0, w_p1, w_p2, t.wifi_color, 0.75)
        if out_active:
            self._create_line_pulse(hub_x + hub_half_w, out_x1, hub_y, out_color, 0.0)
            self._create_line_pulse(hub_x + hub_half_w, out_x1, hub_y, out_color, 0.5)

        # Left node: Ethernet
        self._draw_pill(
            left_x1, eth_y - 19, left_x2, eth_y + 19,
            fill=t.bg_well,
            outline=t.border_strong if eth_active else t.border,
            width=1.4 if eth_active else 1.0,
        )
        self.create_oval(left_x1 + 12, eth_y - 3.5, left_x1 + 19, eth_y + 3.5, fill=t.eth_color if self._eth_up else t.text_muted, outline="")
        self.create_text(left_x1 + 27, eth_y - 6, text="Ethernet", anchor="w", fill=t.text_primary if eth_active else t.text_secondary, font=("Segoe UI Semibold", 9))
        self.create_text(left_x1 + 27, eth_y + 8, text=f"↓ {self._eth_speed}", anchor="w", fill=t.text_muted, font=("Consolas", 8))

        # Left node: Wi-Fi
        self._draw_pill(
            left_x1, wifi_y - 19, left_x2, wifi_y + 19,
            fill=t.bg_well,
            outline=t.border_strong if wifi_active else t.border,
            width=1.4 if wifi_active else 1.0,
        )
        self.create_oval(left_x1 + 12, wifi_y - 3.5, left_x1 + 19, wifi_y + 3.5, fill=t.wifi_color if self._wifi_up else t.text_muted, outline="")
        self.create_text(left_x1 + 27, wifi_y - 6, text="Wi-Fi / LTE", anchor="w", fill=t.text_primary if wifi_active else t.text_secondary, font=("Segoe UI Semibold", 9))
        self.create_text(left_x1 + 27, wifi_y + 8, text=f"↓ {self._wifi_speed}", anchor="w", fill=t.text_muted, font=("Consolas", 8))

        # Center Hub
        hub_label = {
            MODE_ETHERNET: "Direct Ethernet",
            MODE_WIFI: "Direct Wi-Fi",
            MODE_COMBINED: "Load Balancer",
            MODE_GAMING: "Gaming Stability",
            MODE_DEFAULT: "Monitoring",
        }.get(self._mode, "Router")
        self._draw_pill(
            hub_x - hub_half_w, hub_y - 24, hub_x + hub_half_w, hub_y + 24,
            fill=t.bg_selected if out_active else t.bg_well,
            outline=out_color if out_active else t.border_strong,
            width=1.5,
        )
        self.create_text(hub_x, hub_y - 6, text=hub_label, fill=t.text_primary, font=("Segoe UI Semibold", 9))
        self.create_text(
            hub_x,
            hub_y + 9,
            text="Local proxy" if self._mode == MODE_COMBINED else ("View only" if self._mode == MODE_DEFAULT else "Direct OS route"),
            fill=t.text_muted,
            font=("Segoe UI", 8),
        )

        # Right node: Aggregate output
        self._draw_pill(
            out_x1, hub_y - 22, out_x2, hub_y + 22,
            fill=t.bg_well,
            outline=t.border_strong if out_active else t.border,
            width=1.4 if out_active else 1.0,
        )
        self.create_text((out_x1 + out_x2) / 2, hub_y - 8, text="Active Throughput", fill=t.text_muted, font=("Segoe UI", 8))
        self.create_text((out_x1 + out_x2) / 2, hub_y + 8, text=f"↓ {self._total_speed}", fill=t.text_primary, font=("Consolas", 11, "bold"))


class SplitBarCanvas(tk.Canvas):
    """Clean proportional bar for Ethernet vs Wi-Fi traffic split."""

    def __init__(self, parent, height: int = 12, **kwargs) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0, **kwargs)
        self._eth_pct = 50
        self._theme = get_theme("graphite")
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_data(self, eth_pct: int, theme: ThemePalette) -> None:
        self._eth_pct = max(0, min(100, int(eth_pct)))
        self._theme = theme
        self.configure(bg=theme.bg_card)
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 120)
        h = max(self.winfo_height(), 10)
        split_x = w * (self._eth_pct / 100.0)
        t = self._theme
        if self._eth_pct > 0:
            self.create_rectangle(0, 2, split_x, h - 2, fill=t.eth_color, outline="")
        if self._eth_pct < 100:
            self.create_rectangle(split_x, 2, w, h - 2, fill=t.wifi_color, outline="")
        if 0 < self._eth_pct < 100:
            self.create_line(split_x, 0, split_x, h, fill=t.bg_card, width=3)


class NetSwitcherApp(Panels, ctk.CTk):
    """Refined Windows desktop application for NetSwitcher."""

    def __init__(self, controller: NetSwitcherController, startup=False) -> None:
        super().__init__()
        self.controller = controller
        self._actions = queue.Queue()
        self._tray = None
        self._closing = False
        self._legacy = not controller.demo_mode and other_instance()
        self.theme: ThemePalette = get_theme(self.controller.config.theme)
        self._log_queue: queue.Queue[str] = queue.Queue()
        self._dirty_state = threading.Event()
        self._busy = False
        self._active_tab = "overview"
        self._anim_phase = 0.0
        self._logo_image: Optional[ctk.CTkImage] = None
        self._ui_cache: Dict[str, object] = {}
        self._controls_enabled: Optional[bool] = None
        self._poll_counter = 0

        self.controller._on_log = self._enqueue_log
        self.controller._on_state_change = self._mark_dirty

        ctk.set_appearance_mode(self.theme.appearance)

        self.title("NetSwitcher 2")
        width, height = 1130, 762
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
                scale = ctk.ScalingTracker.get_window_scaling(self)
                factor = min(1, (rect.right - rect.left - 20) / (width * scale),
                             (rect.bottom - rect.top - 52) / (height * scale))
                if factor < 1:
                    ctk.set_window_scaling(max(.65, factor))
                    ctk.set_widget_scaling(max(.65, factor))
        self.geometry(f"{width}x{height}")
        self.minsize(1030, 705)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._load_brand_assets()

        self._build_ui()
        self._apply_theme_colors()

        for line in self.controller.history.events():
            self._enqueue_log(line)
        self.bind("<Unmap>", self._unmap, add="+")
        if startup and not self._legacy and not self.controller.recovery.data:
            self.after(350, self._hide_to_tray)
        self._job(self._initial_start, self._startup_complete)
        self.after(120, self._poll_updates)

    def _load_brand_assets(self) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        ico_path = base / "assets" / "NetSwitcher.ico"
        if ico_path.exists():
            try:
                self.iconbitmap(str(ico_path))
            except Exception:
                pass

        for candidate in (base / "assets" / "logo.png", base / "docs" / "images" / "logo.png"):
            if candidate.exists():
                try:
                    pil_img = Image.open(candidate).convert("RGBA")
                    self._logo_image = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(28, 28))
                    break
                except Exception:
                    pass

    def _enqueue_log(self, line: str) -> None:
        self._log_queue.put(line)

    def _mark_dirty(self) -> None:
        self._dirty_state.set()

    def _startup_complete(self, _result):
        if self.controller.recovery.data and not self.controller.has_privileges() and not self._legacy:
            self._select_tab("diagnostics")
            if messagebox.askyesno("Previous session interrupted",
                    "NetSwitcher has saved settings to restore. Reopen as administrator to finish recovery?", parent=self):
                self._on_relaunch_admin()

    def _initial_start(self) -> None:
        self.controller.start_background_services()
        self.controller.log("Monitoring started. Select a mode to manage connections.")

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=0)
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ==================== LEFT SIDEBAR ====================
        self.sidebar = ctk.CTkFrame(self, width=248, corner_radius=0, border_width=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar.grid_rowconfigure(9, weight=1)

        # Crisp 1px vertical sidebar divider
        self.sidebar_divider = ctk.CTkFrame(self, width=1, corner_radius=0, border_width=0)
        self.sidebar_divider.grid(row=0, column=1, sticky="ns")

        # Brand Header with embedded logo
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, padx=16, pady=(10, 6), sticky="ew")

        if self._logo_image is not None:
            ctk.CTkLabel(brand, text="", image=self._logo_image).pack(side="left", padx=(0, 10))

        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left", fill="x")
        self.brand_title = ctk.CTkLabel(
            brand_text,
            text="NetSwitcher",
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
        )
        self.brand_title.pack(anchor="w")
        self.brand_sub = ctk.CTkLabel(
            brand_text,
            text="Connection manager   /   2.0",
            font=ctk.CTkFont(family="Segoe UI", size=10),
        )
        self.brand_sub.pack(anchor="w")

        # Section: Routing Mode
        self.lbl_sec_mode = ctk.CTkLabel(
            self.sidebar,
            text="ROUTING MODE",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_sec_mode.grid(row=1, column=0, padx=18, pady=(4, 6), sticky="w")

        self.mode_rows: Dict[str, ModeOptionRow] = {}
        mode_defs = [
            (MODE_GAMING, "Gaming Stability", "Auto-picks lowest-lag link"),
            (MODE_ETHERNET, "Prefer Ethernet", "Use your network cable"),
            (MODE_WIFI, "Prefer Wi-Fi / LTE", "Wireless or hotspot"),
            (MODE_COMBINED, "Combined Links", "Share across both links"),
        ]
        for idx, (m_key, m_title, m_sub) in enumerate(mode_defs, start=2):
            row = ModeOptionRow(
                self.sidebar,
                title=m_title,
                subtitle=m_sub,
                command=lambda k=m_key: self._switch_mode_async(k),
            )
            row.grid(row=idx, column=0, padx=12, pady=2, sticky="ew")
            self.mode_rows[m_key] = row

        # Section: Navigation Views
        self.lbl_sec_views = ctk.CTkLabel(
            self.sidebar,
            text="VIEWS",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_sec_views.grid(row=6, column=0, padx=18, pady=(7, 3), sticky="w")

        nav_holder = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_holder.grid(row=7, column=0, padx=12, sticky="ew")
        nav_holder.grid_columnconfigure(0, weight=1)

        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        for row_i, (tab_key, tab_text) in enumerate(
            [
                ("overview", "  Overview & Telemetry"),
                ("apps", "  App Data Manager"),
                ("proxy", "  Combined Proxy & Apps"),
                ("profiles", "  Profiles & Startup"),
                ("traffic", "  Usage & App Rules"),
                ("diagnostics", "  Diagnostics"),
                ("logs", "  Connection History"),
            ]
        ):
            nbtn = ctk.CTkButton(
                nav_holder,
                text=tab_text,
                height=27,
                corner_radius=7,
                anchor="w",
                font=ctk.CTkFont(family="Segoe UI", size=12),
                command=lambda tk_key=tab_key: self._select_tab(tk_key),
            )
            nbtn.grid(row=row_i, column=0, pady=1, sticky="ew")
            self.nav_buttons[tab_key] = nbtn

        # Bottom Dock: Theme Picker + Reset Defaults
        bottom_dock = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_dock.grid(row=10, column=0, padx=14, pady=(6, 9), sticky="sew")
        bottom_dock.grid_columnconfigure(0, weight=1)

        self.lbl_theme = ctk.CTkLabel(
            bottom_dock,
            text="APPEARANCE",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_theme.grid(row=0, column=0, padx=4, pady=(0, 4), sticky="w")

        self.theme_var = tk.StringVar(value=self.theme.name)
        self.theme_menu = ctk.CTkOptionMenu(
            bottom_dock,
            values=[p.name for p in THEMES.values()],
            variable=self.theme_var,
            height=30,
            corner_radius=7,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_theme_changed,
        )
        self.theme_menu.grid(row=1, column=0, pady=(0, 10), sticky="ew")

        self.reset_btn = ctk.CTkButton(
            bottom_dock,
            text="Emergency restore",
            height=32,
            corner_radius=7,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=lambda: self._switch_mode_async(MODE_DEFAULT),
        )
        self.reset_btn.grid(row=2, column=0, sticky="ew")

        self.reset_help_lbl = ctk.CTkLabel(
            bottom_dock,
            text="Undo this session’s network changes.",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=214,
            justify="left",
            anchor="w",
        )
        self.reset_help_lbl.grid(row=3, column=0, padx=2, pady=(5, 0), sticky="w")

        # ==================== MAIN WORKSPACE ====================
        self.main_area = ctk.CTkFrame(self, corner_radius=0, border_width=0)
        self.main_area.grid(row=0, column=2, sticky="nsew")
        self.main_area.grid_columnconfigure(0, weight=1)
        self.main_area.grid_rowconfigure(2, weight=1)

        # Top Bar + crisp hairline divider
        self.topbar = ctk.CTkFrame(self.main_area, height=58, corner_radius=0, border_width=0)
        self.topbar.grid(row=0, column=0, padx=24, pady=(14, 10), sticky="ew")
        self.topbar.grid_columnconfigure(1, weight=1)

        self.view_title_lbl = ctk.CTkLabel(
            self.topbar,
            text="Overview & Telemetry",
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
        )
        self.view_title_lbl.grid(row=0, column=0, sticky="w")

        top_right = ctk.CTkFrame(self.topbar, fg_color="transparent")
        top_right.grid(row=0, column=2, sticky="e")

        self.priv_badge = ctk.CTkLabel(
            top_right,
            text="● Administrator",
            corner_radius=6,
            padx=10,
            pady=4,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        self.priv_badge.pack(side="left", padx=(0, 8))

        self.relaunch_btn: Optional[ctk.CTkButton] = None
        if not self.controller.has_privileges() and not self.controller.demo_mode:
            self.relaunch_btn = ctk.CTkButton(
                top_right,
                text="Relaunch as Admin",
                width=128,
                height=30,
                corner_radius=7,
                font=ctk.CTkFont(family="Segoe UI", size=12),
                command=self._on_relaunch_admin,
            )
            self.relaunch_btn.pack(side="left", padx=(0, 8))

        self.refresh_btn = ctk.CTkButton(
            top_right,
            text="Refresh",
            width=82,
            height=30,
            corner_radius=7,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_refresh_clicked,
        )
        self.tray_btn = ctk.CTkButton(top_right, text="To tray", width=72, height=30, corner_radius=7,
                                      font=ctk.CTkFont("Segoe UI", 12), command=self._hide_to_tray)
        self.tray_btn.pack(side="left", padx=(0, 8))
        self.refresh_btn.pack(side="left")

        self.topbar_divider = ctk.CTkFrame(self.main_area, height=1, corner_radius=0, border_width=0)
        self.topbar_divider.grid(row=1, column=0, sticky="ew")

        # Tab Container
        self.content_stack = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.content_stack.grid(row=2, column=0, padx=24, pady=(16, 18), sticky="nsew")
        self.content_stack.grid_columnconfigure(0, weight=1)
        self.content_stack.grid_rowconfigure(0, weight=1)

        self.tab_frames: Dict[str, ctk.CTkFrame] = {}
        self._build_overview_tab()
        self._build_proxy_tab()
        self._build_logs_tab()
        self._build_panels()

        self._select_tab("overview")

    def _build_overview_tab(self) -> None:
        frame = ctk.CTkFrame(self.content_stack, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        self.tab_frames["overview"] = frame

        # 1. Live Signal Flow Visualizer Card
        self.flow_card = ctk.CTkFrame(frame, corner_radius=10, border_width=1)
        self.flow_card.grid(row=0, column=0, pady=(0, 14), sticky="ew")
        self.flow_card.grid_columnconfigure(0, weight=1)

        self.flow_canvas = SignalFlowCanvas(self.flow_card, height=110)
        self.flow_canvas.grid(row=0, column=0, padx=10, pady=8, sticky="ew")

        # 2. Side-by-Side Telemetry Cards
        cards = ctk.CTkFrame(frame, fg_color="transparent")
        cards.grid(row=1, column=0, pady=(0, 14), sticky="nsew")
        cards.grid_columnconfigure((0, 1), weight=1, uniform="nic_cards")
        cards.grid_rowconfigure(0, weight=1)

        self.eth_card = self._build_nic_card(cards, "Ethernet", "ethernet", col=0)
        self.wifi_card = self._build_nic_card(cards, "Wi-Fi / LTE", "wifi", col=1)

        # 3. Quick Controls Strip
        self.controls_card = ctk.CTkFrame(frame, corner_radius=10, border_width=1)
        self.controls_card.grid(row=2, column=0, sticky="ew")
        self.controls_card.grid_columnconfigure((0, 1), weight=1, uniform="ctrl_cols")

        left_ctrl = ctk.CTkFrame(self.controls_card, fg_color="transparent")
        left_ctrl.grid(row=0, column=0, padx=(16, 12), pady=12, sticky="nsew")

        self.lbl_method = ctk.CTkLabel(
            left_ctrl,
            text="HOW SWITCHING WORKS",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_method.pack(anchor="w", pady=(0, 5))

        self.strategy_var = tk.StringVar(
            value="Fast Metric" if self.controller.config.switch_strategy == "metric" else "Strict Disable"
        )
        self.strategy_seg = ctk.CTkSegmentedButton(
            left_ctrl,
            values=["Fast Metric", "Strict Disable"],
            variable=self.strategy_var,
            height=30,
            corner_radius=7,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_strategy_changed,
        )
        self.strategy_seg.pack(anchor="w")

        self.strategy_help_lbl = ctk.CTkLabel(
            left_ctrl,
            text=STRATEGY_HELP_TEXT.get(self.controller.config.switch_strategy, STRATEGY_HELP_TEXT["metric"]),
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=345,
            justify="left",
            anchor="w",
        )
        self.strategy_help_lbl.pack(anchor="w", pady=(6, 0))

        right_ctrl = ctk.CTkFrame(self.controls_card, fg_color="transparent")
        right_ctrl.grid(row=0, column=1, padx=(12, 16), pady=12, sticky="nsew")

        self.lbl_backup = ctk.CTkLabel(
            right_ctrl,
            text="AUTOMATIC BACKUP",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_backup.pack(anchor="w", pady=(0, 5))

        self.failover_var = tk.BooleanVar(value=self.controller.config.auto_failover)
        self.failover_switch = ctk.CTkSwitch(
            right_ctrl,
            text="Auto-switch if active internet drops",
            variable=self.failover_var,
            command=self._on_failover_toggled,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.failover_switch.pack(anchor="w")

        self.failover_help_lbl = ctk.CTkLabel(
            right_ctrl,
            text="Watches both connections in the background and switches to your backup if your main internet stops responding.",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=345,
            justify="left",
            anchor="w",
        )
        self.failover_help_lbl.pack(anchor="w", pady=(6, 0))

        self.controls_divider = ctk.CTkFrame(self.controls_card, height=1, corner_radius=0, border_width=0)
        self.controls_divider.grid(row=1, column=0, columnspan=2, padx=16, sticky="ew")

        self.mode_hint_lbl = ctk.CTkLabel(
            self.controls_card,
            text="Direct Windows routing is active for full native hardware speed.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            anchor="w",
        )
        self.mode_hint_lbl.configure(wraplength=665, justify="left")
        self.mode_hint_lbl.grid(row=2, column=0, columnspan=2, padx=16, pady=(8, 10), sticky="ew")

    def _build_nic_card(self, parent: ctk.CTkFrame, title: str, key: str, col: int) -> Dict[str, object]:
        card = ctk.CTkFrame(parent, corner_radius=10, border_width=1)
        padx = (0, 7) if col == 0 else (7, 0)
        card.grid(row=0, column=col, padx=padx, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(3, weight=1)

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, padx=16, pady=(14, 8), sticky="ew")
        head.grid_columnconfigure(1, weight=1)

        accent_dot = ctk.CTkLabel(head, text="●", font=ctk.CTkFont(size=12))
        accent_dot.grid(row=0, column=0, padx=(0, 7))

        title_lbl = ctk.CTkLabel(
            head,
            text=title,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        title_lbl.grid(row=0, column=1, sticky="w")

        status_pill = ctk.CTkLabel(
            head,
            text="Checking",
            corner_radius=6,
            padx=9,
            pady=3,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        status_pill.grid(row=0, column=2, sticky="e")

        var = tk.StringVar(value="(None)")
        dropdown = ctk.CTkOptionMenu(
            card,
            values=["(None)"],
            variable=var,
            height=30,
            corner_radius=7,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=lambda _v, k=key: self._on_adapter_selected(k),
        )
        dropdown.grid(row=1, column=0, padx=16, pady=(0, 12), sticky="ew")

        # Speed Readout Row
        speed_row = ctk.CTkFrame(card, fg_color="transparent")
        speed_row.grid(row=2, column=0, padx=16, pady=(0, 8), sticky="ew")
        speed_row.grid_columnconfigure(2, weight=1)

        arrow_lbl = ctk.CTkLabel(
            speed_row,
            text="↓",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
        )
        arrow_lbl.grid(row=0, column=0, padx=(0, 5), sticky="w")

        down_lbl = ctk.CTkLabel(
            speed_row,
            text="0.00 Mbps",
            font=ctk.CTkFont(family="Consolas", size=22, weight="bold"),
        )
        down_lbl.grid(row=0, column=1, sticky="w")

        up_peak_lbl = ctk.CTkLabel(
            speed_row,
            text="↑ 0.00 Mbps\nPeak 0.00 Mbps",
            font=ctk.CTkFont(family="Consolas", size=10),
            justify="right",
        )
        up_peak_lbl.grid(row=0, column=2, sticky="e")

        # Live Sparkline
        spark_box = ctk.CTkFrame(card, corner_radius=8, border_width=1)
        spark_box.grid(row=3, column=0, padx=16, pady=(2, 12), sticky="nsew")
        spark_box.grid_columnconfigure(0, weight=1)
        spark_box.grid_rowconfigure(0, weight=1)

        spark = SparklineCanvas(spark_box, height=82)
        spark.grid(row=0, column=0, padx=4, pady=4, sticky="nsew")

        # Metadata Footer
        meta_box = ctk.CTkFrame(card, corner_radius=8)
        meta_box.grid(row=4, column=0, padx=16, pady=(0, 14), sticky="ew")
        meta_box.grid_columnconfigure((0, 1), weight=1)

        meta_left = ctk.CTkLabel(
            meta_box,
            text="IP: Unknown\nRouter: Unknown",
            font=ctk.CTkFont(family="Consolas", size=10),
            justify="left",
            anchor="w",
        )
        meta_left.grid(row=0, column=0, padx=10, pady=8, sticky="w")

        meta_right = ctk.CTkLabel(
            meta_box,
            text="Priority: Unknown\nMax Link: Unknown",
            font=ctk.CTkFont(family="Consolas", size=10),
            justify="right",
            anchor="e",
        )
        meta_right.grid(row=0, column=1, padx=10, pady=8, sticky="e")

        return {
            "card": card,
            "accent_dot": accent_dot,
            "title_lbl": title_lbl,
            "status_pill": status_pill,
            "var": var,
            "dropdown": dropdown,
            "arrow_lbl": arrow_lbl,
            "down_lbl": down_lbl,
            "up_peak_lbl": up_peak_lbl,
            "spark_box": spark_box,
            "spark": spark,
            "meta_box": meta_box,
            "meta_left": meta_left,
            "meta_right": meta_right,
        }

    def _build_proxy_tab(self) -> None:
        frame = ctk.CTkFrame(self.content_stack, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_columnconfigure((0, 1), weight=1, uniform="proxy_cols")
        frame.grid_rowconfigure(0, weight=1)
        self.tab_frames["proxy"] = frame

        # Left Card
        self.proxy_cfg_card = ctk.CTkFrame(frame, corner_radius=10, border_width=1)
        self.proxy_cfg_card.grid(row=0, column=0, padx=(0, 7), sticky="nsew")
        self.proxy_cfg_card.grid_columnconfigure(0, weight=1)

        self.lbl_p_cfg = ctk.CTkLabel(
            self.proxy_cfg_card,
            text="Combined Mode Settings",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        self.lbl_p_cfg.grid(row=0, column=0, padx=18, pady=(16, 2), sticky="w")

        self.lbl_p_intro = ctk.CTkLabel(
            self.proxy_cfg_card,
            text="Controls how Combined Mode shares your internet traffic between Ethernet and Wi-Fi.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            wraplength=340,
            justify="left",
            anchor="w",
        )
        self.lbl_p_intro.grid(row=1, column=0, padx=18, pady=(0, 16), sticky="w")

        self.lbl_policy = ctk.CTkLabel(
            self.proxy_cfg_card,
            text="How should websites & connections be divided?",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.lbl_policy.grid(row=2, column=0, padx=18, pady=(0, 6), sticky="w")

        self.policy_var = tk.StringVar(
            value=POLICY_KEY_TO_DISPLAY.get(
                self.controller.config.balance_policy, "Sticky by Host (Recommended)"
            )
        )
        self.policy_menu = ctk.CTkOptionMenu(
            self.proxy_cfg_card,
            values=list(POLICY_DISPLAY_TO_KEY.keys()),
            variable=self.policy_var,
            height=32,
            corner_radius=7,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=self._on_policy_changed,
        )
        self.policy_menu.grid(row=3, column=0, padx=18, pady=(0, 6), sticky="ew")

        self.policy_help_lbl = ctk.CTkLabel(
            self.proxy_cfg_card,
            text=POLICY_HELP_TEXT.get(self.controller.config.balance_policy, POLICY_HELP_TEXT["sticky_host"]),
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=340,
            justify="left",
            anchor="w",
        )
        self.policy_help_lbl.grid(row=4, column=0, padx=18, pady=(0, 18), sticky="w")

        self.weight_lbl = ctk.CTkLabel(
            self.proxy_cfg_card,
            text=self._weight_text(self.controller.config.ethernet_weight),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.weight_lbl.grid(row=5, column=0, padx=18, pady=(0, 6), sticky="w")

        self.split_bar = SplitBarCanvas(self.proxy_cfg_card, height=12)
        self.split_bar.grid(row=6, column=0, padx=18, pady=(0, 8), sticky="ew")

        self.weight_slider = ctk.CTkSlider(
            self.proxy_cfg_card,
            from_=0,
            to=100,
            number_of_steps=20,
            command=self._on_weight_changed,
        )
        self.weight_slider.set(self.controller.config.ethernet_weight)
        self.weight_slider.grid(row=7, column=0, padx=18, pady=(0, 4), sticky="ew")

        self.weight_help_lbl = ctk.CTkLabel(
            self.proxy_cfg_card,
            text="Slide toward whichever connection is faster or has more data allowance.",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=340,
            justify="left",
            anchor="w",
        )
        self.weight_help_lbl.grid(row=8, column=0, padx=18, pady=(0, 18), sticky="w")

        self.sys_proxy_var = tk.BooleanVar(value=self.controller.config.apply_system_proxy)
        self.sys_proxy_switch = ctk.CTkSwitch(
            self.proxy_cfg_card,
            text="Use Windows browser proxy in Combined mode",
            variable=self.sys_proxy_var,
            command=self._on_sys_proxy_toggled,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.sys_proxy_switch.grid(row=9, column=0, padx=18, pady=(2, 4), sticky="w")

        self.proxy_explain_lbl = ctk.CTkLabel(
            self.proxy_cfg_card,
            text=(
                "Applies the local proxy to Chrome, Edge, and Windows apps while Combined Mode is active. "
                "Restores your original Windows proxy settings automatically when you switch away or close the app."
            ),
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=340,
            justify="left",
            anchor="w",
        )
        self.proxy_explain_lbl.grid(row=10, column=0, padx=18, pady=(2, 16), sticky="w")

        # Right Card
        self.proxy_ep_card = ctk.CTkFrame(frame, corner_radius=10, border_width=1)
        self.proxy_ep_card.grid(row=0, column=1, padx=(7, 0), sticky="nsew")
        self.proxy_ep_card.grid_columnconfigure(0, weight=1)

        ep_head = ctk.CTkFrame(self.proxy_ep_card, fg_color="transparent")
        ep_head.grid(row=0, column=0, padx=18, pady=(16, 2), sticky="ew")
        ep_head.grid_columnconfigure(0, weight=1)

        self.lbl_p_ep = ctk.CTkLabel(
            ep_head,
            text="App Routing Addresses",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        self.lbl_p_ep.grid(row=0, column=0, sticky="w")

        self.proxy_status_pill = ctk.CTkLabel(
            ep_head,
            text="Stopped",
            corner_radius=6,
            padx=9,
            pady=3,
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.proxy_status_pill.grid(row=0, column=1, sticky="e")

        self.lbl_ep_intro = ctk.CTkLabel(
            self.proxy_ep_card,
            text="Optional: paste an address into any app's Proxy settings to choose which connection that app uses.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            wraplength=340,
            justify="left",
            anchor="w",
        )
        self.lbl_ep_intro.grid(row=1, column=0, padx=18, pady=(0, 12), sticky="w")

        self.endpoint_rows: List[Dict[str, object]] = []
        ep_defs = [
            ("http", "Shared Web (HTTP/S)", "Spreads websites & downloads across both links"),
            ("socks", "Shared Apps (SOCKS5)", "For download managers & apps supporting SOCKS5"),
            ("eth_pin", "Lock App → Ethernet", "Forces a specific app to use only your cable"),
            ("wifi_pin", "Lock App → Wi-Fi / LTE", "Forces a specific app onto Wi-Fi (keeps cable free)"),
        ]
        for idx, (ekey, ename, edesc) in enumerate(ep_defs, start=2):
            box = ctk.CTkFrame(self.proxy_ep_card, corner_radius=8, border_width=1)
            box.grid(row=idx, column=0, padx=18, pady=5, sticky="ew")
            box.grid_columnconfigure(0, weight=1)

            lbl_n = ctk.CTkLabel(
                box,
                text=ename,
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                anchor="w",
            )
            lbl_n.grid(row=0, column=0, padx=(12, 6), pady=(8, 0), sticky="w")

            addr_lbl = ctk.CTkLabel(
                box,
                text="127.0.0.1",
                font=ctk.CTkFont(family="Consolas", size=11),
            )
            addr_lbl.grid(row=0, column=1, padx=(4, 8), pady=(8, 0), sticky="e")

            copy_btn = ctk.CTkButton(
                box,
                text="Copy",
                width=52,
                height=25,
                corner_radius=6,
                border_width=1,
                font=ctk.CTkFont(family="Segoe UI", size=11),
                command=lambda k=ekey: self._copy_endpoint(k),
            )
            copy_btn.grid(row=0, column=2, padx=(0, 10), pady=(8, 0), sticky="e")

            lbl_d = ctk.CTkLabel(
                box,
                text=edesc,
                font=ctk.CTkFont(family="Segoe UI", size=10),
                anchor="w",
                justify="left",
            )
            lbl_d.grid(row=1, column=0, columnspan=3, padx=12, pady=(2, 8), sticky="ew")

            self.endpoint_rows.append(
                {
                    "key": ekey,
                    "box": box,
                    "name_lbl": lbl_n,
                    "desc_lbl": lbl_d,
                    "addr_lbl": addr_lbl,
                    "copy_btn": copy_btn,
                }
            )

        self.proxy_stats_box = ctk.CTkFrame(self.proxy_ep_card, corner_radius=8)
        self.proxy_stats_box.grid(row=6, column=0, padx=18, pady=(12, 16), sticky="ew")
        self.proxy_stats_box.grid_columnconfigure(0, weight=1)

        self.proxy_stats_lbl = ctk.CTkLabel(
            self.proxy_stats_box,
            text="Proxy Traffic Counters\nEthernet:  0 active ·    0 total · ↑ 0 B / ↓ 0 B\nWi-Fi:     0 active ·    0 total · ↑ 0 B / ↓ 0 B",
            font=ctk.CTkFont(family="Consolas", size=10),
            justify="left",
            anchor="w",
        )
        self.proxy_stats_lbl.grid(row=0, column=0, padx=12, pady=10, sticky="w")

    def _build_logs_tab(self) -> None:
        frame = ctk.CTkFrame(self.content_stack, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=1)
        self.tab_frames["logs"] = frame

        self.log_card = ctk.CTkFrame(frame, corner_radius=10, border_width=1)
        self.log_card.grid(row=0, column=0, sticky="nsew")
        self.log_card.grid_columnconfigure(0, weight=1)
        self.log_card.grid_rowconfigure(1, weight=1)

        lhead = ctk.CTkFrame(self.log_card, fg_color="transparent")
        lhead.grid(row=0, column=0, padx=16, pady=(14, 8), sticky="ew")
        lhead.grid_columnconfigure(0, weight=1)

        self.lbl_log_hdr = ctk.CTkLabel(
            lhead,
            text="Connection history",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        self.lbl_log_hdr.grid(row=0, column=0, sticky="w")

        self.lbl_log_sub = ctk.CTkLabel(
            lhead,
            text="Last 1,000 local events, including outages, switches and minute-by-minute quality.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
        )
        self.lbl_log_sub.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.clear_log_btn = ctk.CTkButton(
            lhead,
            text="Clear",
            width=72,
            height=28,
            corner_radius=6,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            command=self._clear_log,
        )
        self.clear_log_btn.grid(row=0, column=1, rowspan=2, sticky="e")

        self.log_box = ctk.CTkTextbox(
            self.log_card,
            font=ctk.CTkFont(family="Consolas", size=11),
            corner_radius=8,
            border_width=1,
            state="disabled",
        )
        self.log_box.grid(row=1, column=0, padx=16, pady=(4, 16), sticky="nsew")

    # ------------------------------------------------------------------
    # Theme Application
    # ------------------------------------------------------------------
    def _apply_theme_colors(self) -> None:
        t = self.theme
        ctk.set_appearance_mode(t.appearance)
        self.configure(fg_color=t.bg_app)
        self.sidebar.configure(fg_color=t.bg_sidebar)
        self.sidebar_divider.configure(fg_color=t.border)
        self.main_area.configure(fg_color=t.bg_app)
        self.topbar.configure(fg_color=t.bg_app)
        self.topbar_divider.configure(fg_color=t.border)
        self.controls_divider.configure(fg_color=t.border)

        self.brand_title.configure(text_color=t.text_primary)
        self.brand_sub.configure(text_color=t.text_muted)
        for lbl in (
            self.lbl_sec_mode,
            self.lbl_sec_views,
            self.lbl_theme,
            self.lbl_method,
            self.lbl_backup,
            self.reset_help_lbl,
            self.strategy_help_lbl,
            self.failover_help_lbl,
            self.lbl_p_intro,
            self.policy_help_lbl,
            self.weight_help_lbl,
            self.lbl_ep_intro,
            self.lbl_log_sub,
        ):
            lbl.configure(text_color=t.text_muted)

        self.view_title_lbl.configure(text_color=t.text_primary)
        self.refresh_btn.configure(
            fg_color=t.bg_card,
            hover_color=t.bg_hover,
            border_color=t.border_strong,
            text_color=t.text_primary,
        )
        self.reset_btn.configure(
            fg_color=t.bg_well,
            hover_color=t.bg_hover,
            border_color=t.border_strong,
            text_color=t.text_secondary,
        )
        self.theme_menu.configure(
            fg_color=t.bg_card,
            button_color=t.bg_hover,
            button_hover_color=t.border_strong,
            text_color=t.text_primary,
        )

        # Quiet tinted privilege pill
        if self.controller.demo_mode:
            self.priv_badge.configure(text="● Demo Mode", fg_color=t.warn_bg, text_color=t.warn_color)
        elif self.controller.has_privileges():
            self.priv_badge.configure(text="● Administrator", fg_color=t.ok_bg, text_color=t.ok_color)
        else:
            self.priv_badge.configure(text="● Standard User", fg_color=t.warn_bg, text_color=t.warn_color)
        if self.relaunch_btn is not None:
            self.relaunch_btn.configure(fg_color=t.accent, hover_color=t.accent_hover, text_color=t.accent_fg)

        for card in (self.flow_card, self.controls_card, self.proxy_cfg_card, self.proxy_ep_card, self.log_card):
            card.configure(fg_color=t.bg_card, border_color=t.border)

        # NIC cards
        for key, c in (("ethernet", self.eth_card), ("wifi", self.wifi_card)):
            accent = t.eth_color if key == "ethernet" else t.wifi_color
            fill = t.eth_fill if key == "ethernet" else t.wifi_fill
            c["card"].configure(fg_color=t.bg_card, border_color=t.border)
            c["accent_dot"].configure(text_color=accent)
            c["title_lbl"].configure(text_color=t.text_primary)
            c["dropdown"].configure(
                fg_color=t.bg_well,
                button_color=t.bg_hover,
                button_hover_color=t.border_strong,
                text_color=t.text_primary,
            )
            c["arrow_lbl"].configure(text_color=accent)
            c["down_lbl"].configure(text_color=t.text_primary)
            c["up_peak_lbl"].configure(text_color=t.text_muted)
            c["spark_box"].configure(fg_color=t.bg_well, border_color=t.border)
            c["spark"].set_style(t.bg_well, accent, fill, t.grid_line, t.text_muted)
            c["meta_box"].configure(fg_color=t.bg_well)
            c["meta_left"].configure(text_color=t.text_secondary)
            c["meta_right"].configure(text_color=t.text_secondary)

        # Overview controls (clean restrained segmented control)
        self.strategy_seg.configure(
            fg_color=t.bg_well,
            selected_color=t.bg_selected,
            selected_hover_color=t.bg_hover,
            unselected_color=t.bg_well,
            unselected_hover_color=t.bg_hover,
            text_color=t.text_primary,
        )
        self.failover_switch.configure(progress_color=t.accent, text_color=t.text_primary)
        self.mode_hint_lbl.configure(text_color=t.text_secondary)

        # Proxy tab
        self.lbl_p_cfg.configure(text_color=t.text_primary)
        self.lbl_p_ep.configure(text_color=t.text_primary)
        self.lbl_policy.configure(text_color=t.text_primary)
        self.policy_menu.configure(
            fg_color=t.bg_well,
            button_color=t.bg_hover,
            button_hover_color=t.border_strong,
            text_color=t.text_primary,
        )
        self.weight_lbl.configure(text_color=t.text_primary)
        self.weight_slider.configure(progress_color=t.eth_color, button_color=t.text_primary, button_hover_color=t.accent)
        self.split_bar.set_data(self.controller.config.ethernet_weight, t)
        self.sys_proxy_switch.configure(progress_color=t.accent, text_color=t.text_primary)
        self.proxy_explain_lbl.configure(text_color=t.text_muted)
        self.proxy_stats_box.configure(fg_color=t.bg_well)
        self.proxy_stats_lbl.configure(text_color=t.text_secondary)

        for row in self.endpoint_rows:
            row["box"].configure(fg_color=t.bg_well, border_color=t.border)
            row["name_lbl"].configure(text_color=t.text_primary)
            row["desc_lbl"].configure(text_color=t.text_muted)
            row["addr_lbl"].configure(text_color=t.accent)
            row["copy_btn"].configure(
                fg_color=t.bg_card,
                hover_color=t.bg_hover,
                border_color=t.border_strong,
                text_color=t.text_primary,
            )

        # Logs tab
        self.lbl_log_hdr.configure(text_color=t.text_primary)
        self.clear_log_btn.configure(
            fg_color=t.bg_well,
            hover_color=t.bg_hover,
            border_color=t.border_strong,
            text_color=t.text_primary,
        )
        self.log_box.configure(fg_color=t.bg_well, border_color=t.border, text_color=t.text_secondary)

        self.tray_btn.configure(fg_color=t.bg_selected, text_color=t.text_primary, hover_color=t.bg_hover)
        self._paint_panels()
        self._ui_cache.clear()
        self._refresh_nav_styles()
        self._render_state()

    def _select_tab(self, tab_key: str) -> None:
        self._active_tab = tab_key
        self._render_panels()
        titles = {
            "overview": "Overview & Telemetry",
            "apps": "App Data Manager",
            "proxy": "Combined Proxy & Apps",
            "profiles": "Profiles & Startup",
            "traffic": "Usage & App Rules",
            "diagnostics": "Diagnostics",
            "logs": "Connection History",
        }
        self.view_title_lbl.configure(text=titles.get(tab_key, "NetSwitcher"))
        self.tab_frames[tab_key].tkraise()
        self._refresh_nav_styles()

    def _refresh_nav_styles(self) -> None:
        t = self.theme
        for key, btn in self.nav_buttons.items():
            if key == self._active_tab:
                btn.configure(
                    fg_color=t.bg_selected,
                    hover_color=t.bg_selected,
                    text_color=t.text_primary,
                    font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color=t.bg_hover,
                    text_color=t.text_secondary,
                    font=ctk.CTkFont(family="Segoe UI", size=12),
                )

    # ------------------------------------------------------------------
    # Event Handlers
    # ------------------------------------------------------------------
    @staticmethod
    def _weight_text(eth_weight: int) -> str:
        return f"Traffic Split   ·   Ethernet {eth_weight}%   /   Wi-Fi {100 - eth_weight}%"

    def _on_theme_changed(self, display_name: str) -> None:
        key = THEME_NAME_TO_KEY.get(display_name, "graphite")
        self.theme = get_theme(key)
        self.controller.update_settings(theme=key)
        self._apply_theme_colors()

    def _on_relaunch_admin(self) -> None:
        if relaunch_as_admin(["--handoff"]):
            self._on_close()
        else:
            messagebox.showwarning("Elevation Cancelled", "Administrator permission was not granted.")

    def _on_refresh_clicked(self):
        def scan():
            self._legacy = not self.controller.demo_mode and other_instance()
            if not self.controller._ready:
                self.controller.start_background_services()
            self.controller.refresh_adapters()
            self.controller.monitor.check_once()
            self.controller.log("Refreshed network adapters.")
        self._job(scan)

    def _on_adapter_selected(self, _key):
        eth = self.eth_card["var"].get()
        wifi = self.wifi_card["var"].get()
        self._job(lambda: self.controller.set_selected_adapters(
            "" if eth == "(None)" else eth, "" if wifi == "(None)" else wifi))

    def _on_strategy_changed(self, value):
        method = "metric" if value == "Fast Metric" else "strict"
        self._job(lambda: self.controller.update_settings(switch_strategy=method))

    def _on_failover_toggled(self):
        enabled = bool(self.failover_var.get())
        self._job(lambda: self.controller.update_settings(auto_failover=enabled))

    def _on_sys_proxy_toggled(self):
        enabled = bool(self.sys_proxy_var.get())
        self._job(lambda: self.controller.update_settings(apply_system_proxy=enabled))

    def _on_policy_changed(self, display_val):
        self._job(lambda: self.controller.update_settings(balance_policy=POLICY_DISPLAY_TO_KEY[display_val]))

    def _on_weight_changed(self, raw_val):
        w = int(round(raw_val))
        self.weight_lbl.configure(text=self._weight_text(w))
        self.split_bar.set_data(w, self.theme)
        if getattr(self, "_pending_weight", None):
            self.after_cancel(self._pending_weight)
        def commit():
            self._pending_weight = None
            self._job(lambda: self.controller.update_settings(ethernet_weight=w))
        self._pending_weight = self.after(300, commit)

    def _sync_controls(self):
        cfg = self.controller.config
        strict = cfg.switch_strategy == "strict"
        self.strategy_var.set("Strict Disable" if strict else "Fast Metric")
        self.strategy_help_lbl.configure(text=STRATEGY_HELP_TEXT[cfg.switch_strategy])
        self.failover_var.set(cfg.auto_failover)
        self.failover_switch.configure(state="disabled" if strict else "normal")
        self.failover_help_lbl.configure(text=(
            "Strict Disable turns off the standby adapter. Select Fast Metric to use automatic backup."
            if strict else "Direct modes use the backup when your preferred link fails. Gaming always monitors both links."))
        self.sys_proxy_var.set(cfg.apply_system_proxy)
        self.policy_var.set(POLICY_KEY_TO_DISPLAY[cfg.balance_policy])
        self.policy_help_lbl.configure(text=POLICY_HELP_TEXT[cfg.balance_policy])
        self.weight_slider.set(cfg.ethernet_weight)
        self.weight_slider.configure(state="disabled" if cfg.balance_policy in ("adaptive", "round_robin") else "normal")
        self.weight_help_lbl.configure(text={
            "adaptive": "Live target for new connections. The split adapts as link quality and demand change.",
            "round_robin": "New connections alternate between available links."
        }.get(cfg.balance_policy, "Adjust the share of new connections. Existing streams keep their original route."))
        self._ui_cache.clear()
        self._mark_dirty()

    def _get_endpoint_address(self, key: str) -> str:
        p = self.controller.proxy
        ports = {
            "http": p.bound_http_port if p.is_running else self.controller.config.http_proxy_port,
            "socks": p.bound_socks_port if p.is_running else self.controller.config.socks_proxy_port,
            "eth_pin": p.bound_ethernet_pin_port if p.is_running else self.controller.config.ethernet_pin_port,
            "wifi_pin": p.bound_wifi_pin_port if p.is_running else self.controller.config.wifi_pin_port,
        }
        return f"127.0.0.1:{ports[key]}"

    def _copy_endpoint(self, key: str) -> None:
        addr = self._get_endpoint_address(key)
        self.clipboard_clear()
        self.clipboard_append(addr)
        for row in self.endpoint_rows:
            if row["key"] == key:
                btn: ctk.CTkButton = row["copy_btn"]  # type: ignore[assignment]
                btn.configure(text="Copied")
                self.after(1100, lambda b=btn: b.configure(text="Copy"))
                break

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.controller.history.clear_events()
        self.log_box.configure(state="disabled")

    def _switch_mode_async(self, mode):
        if self._allow_switch():
            self._legacy = False
            self._job(lambda: self.controller.set_mode(mode))

    def _set_mode_controls_enabled(self, enabled: bool) -> None:
        if self._controls_enabled == enabled:
            return
        self._controls_enabled = enabled
        for row in self.mode_rows.values():
            row.set_enabled(enabled)
        state = "normal" if enabled else "disabled"
        self.reset_btn.configure(state=state)
        for control in (self.refresh_btn, self.sys_proxy_switch, self.strategy_seg, self.policy_menu, self.check_button):
            control.configure(state=state)
        self.failover_switch.configure(state=state if self.controller.config.switch_strategy != "strict" else "disabled")
        for card in (self.eth_card, self.wifi_card):
            card["dropdown"].configure(state=state if self.controller.current_mode == MODE_DEFAULT else "disabled")

    def _set_if_changed(self, cache_key: str, value: object, apply_fn: Callable[[], None]) -> None:
        if self._ui_cache.get(cache_key) == value:
            return
        self._ui_cache[cache_key] = value
        apply_fn()

    # ------------------------------------------------------------------
    # Periodic UI Refresh & Animation
    # ------------------------------------------------------------------
    def _poll_updates(self) -> None:
        self._drain_actions()
        if self._closing:
            try:
                if self.winfo_exists():
                    self.after(100, self._poll_updates)
            except tk.TclError:
                pass
            return
        new_lines: List[str] = []
        while True:
            try:
                new_lines.append(self._log_queue.get_nowait())
            except queue.Empty:
                break
        if new_lines:
            self.log_box.configure(state="normal")
            for line in new_lines:
                self.log_box.insert("end", line + "\n")
            if int(self.log_box.index("end-1c").split(".")[0]) > 1001:
                self.log_box.delete("1.0", "end-1001l")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self._anim_phase = (self._anim_phase + 0.025) % 1.0
        self._poll_counter += 1

        # Full state diff every 500ms (or immediately when controller signals a change);
        # in between, only smoothly advance the canvas signal pulses with zero widget redraws.
        if self._dirty_state.is_set() or (self._poll_counter % 4 == 0):
            self._dirty_state.clear()
            self._render_state()
        elif self._active_tab == "overview":
            self.flow_canvas._phase = self._anim_phase
            self.flow_canvas._update_pulse_positions()

        self.after(125, self._poll_updates)

    def _render_state(self) -> None:
        t = self.theme
        if not self._busy:
            self._set_mode_controls_enabled(True)

        self._render_panels()
        adapters: List[AdapterInfo] = list(self.controller.adapters)
        names = ("(None)",) + tuple(a.name for a in adapters)

        health = self.controller.get_health_snapshot()
        stats = self.controller.get_proxy_stats()
        telem = self.controller.get_telemetry_snapshot()

        eth_up = False
        wifi_up = False

        for key, card in (("ethernet", self.eth_card), ("wifi", self.wifi_card)):
            dropdown: ctk.CTkOptionMenu = card["dropdown"]  # type: ignore[assignment]
            var: tk.StringVar = card["var"]  # type: ignore[assignment]
            self._set_if_changed(
                f"dd_vals_{key}",
                names,
                lambda dd=dropdown, vals=list(names): dd.configure(values=vals),
            )

            selected = (
                self.controller.config.ethernet_adapter
                if key == "ethernet"
                else self.controller.config.wifi_adapter
            )
            desired_sel = selected if selected in names else "(None)"
            if var.get() != desired_sel:
                var.set(desired_sel)

            adapter = self.controller.get_adapter(key)
            h = health.get(key)
            tm = telem.get(key)

            pill: ctk.CTkLabel = card["status_pill"]  # type: ignore[assignment]
            down_lbl: ctk.CTkLabel = card["down_lbl"]  # type: ignore[assignment]
            up_peak_lbl: ctk.CTkLabel = card["up_peak_lbl"]  # type: ignore[assignment]
            spark: SparklineCanvas = card["spark"]  # type: ignore[assignment]
            meta_left: ctk.CTkLabel = card["meta_left"]  # type: ignore[assignment]
            meta_right: ctk.CTkLabel = card["meta_right"]  # type: ignore[assignment]

            is_online = False
            if adapter is None:
                pill_state = ("Not selected", t.bg_well, t.text_muted)
                left_txt = "IP: Unknown\nRouter: Unknown"
                right_txt = "Priority: Unknown\nMax Link: Unknown"
            else:
                if adapter.status.lower() == "disabled":
                    pill_state = ("Disabled", t.bg_well, t.text_muted)
                elif h and h.last_checked > 0 and h.source == adapter.ipv4:
                    if h.online:
                        is_online = True
                        lat = f"{h.latency_ms:.0f} ms" if h.latency_ms is not None else "OK"
                        jit = f" ±{h.jitter_ms:.0f}" if (h.jitter_ms is not None and h.jitter_ms > 0) else ""
                        loss_str = f" · {h.loss_pct:.0f}% failed" if h.loss_pct > 0 else ""
                        pill_state = (f"● Online · {lat}{jit}{loss_str}", t.ok_bg, t.ok_color)
                    else:
                        pill_state = ("● Offline", t.err_bg, t.err_color)
                elif adapter.is_up:
                    is_online = True
                    pill_state = ("● Connected", t.bg_selected, t.accent)
                else:
                    pill_state = (f"● {adapter.status}", t.err_bg, t.err_color)

                if adapter.metric is None:
                    priority_txt = "Unknown"
                elif adapter.auto_metric:
                    priority_txt = f"Auto ({adapter.metric})"
                elif adapter.metric <= 10:
                    priority_txt = f"Primary ({adapter.metric})"
                elif adapter.metric >= 100:
                    priority_txt = f"Standby ({adapter.metric})"
                else:
                    priority_txt = f"Balanced ({adapter.metric})"
                left_txt = f"IP: {adapter.ipv4 or 'Unknown'}\nRouter: {adapter.gateway or 'Unknown'}"
                right_txt = f"Priority: {priority_txt}\nMax Link: {adapter.link_speed or 'Unknown'}"

            self._set_if_changed(
                f"pill_{key}",
                pill_state,
                lambda p=pill, st=pill_state: p.configure(text=st[0], fg_color=st[1], text_color=st[2]),
            )
            self._set_if_changed(f"ml_{key}", left_txt, lambda l=meta_left, txt=left_txt: l.configure(text=txt))
            self._set_if_changed(f"mr_{key}", right_txt, lambda l=meta_right, txt=right_txt: l.configure(text=txt))

            if key == "ethernet":
                eth_up = is_online
            else:
                wifi_up = is_online

            if tm is not None:
                down_txt = format_mbps(tm.down_mbps)
                up_txt = f"↑ {format_mbps(tm.up_mbps)}\nPeak {format_mbps(tm.peak_down_mbps)}"
                self._set_if_changed(f"dn_{key}", down_txt, lambda l=down_lbl, txt=down_txt: l.configure(text=txt))
                self._set_if_changed(f"up_{key}", up_txt, lambda l=up_peak_lbl, txt=up_txt: l.configure(text=txt))
                spark.set_values(tm.history_down)

        # Flow Visualizer
        eth_d = telem["ethernet"].down_mbps if "ethernet" in telem else 0.0
        wifi_d = telem["wifi"].down_mbps if "wifi" in telem else 0.0
        self.flow_canvas.update_data(
            theme=t,
            mode=self.controller.current_mode,
            eth_up=eth_up,
            wifi_up=wifi_up,
            eth_speed=format_mbps(eth_d),
            wifi_speed=format_mbps(wifi_d),
            total_speed=format_mbps(eth_d + wifi_d),
            phase=self._anim_phase,
            gaming_active_link=self.controller.gaming_active_link,
        )

        # Sidebar Mode Rows (internally diff-guarded)
        mode = self.controller.current_mode
        mode_accents = {
            MODE_GAMING: t.ok_color,
            MODE_ETHERNET: t.eth_color,
            MODE_WIFI: t.wifi_color,
            MODE_COMBINED: t.combined_color,
        }
        for m_key, row in self.mode_rows.items():
            row.apply_state(t, selected=(mode == m_key), accent_color=mode_accents[m_key])

        # Contextual Mode Hint
        c = self.controller
        hint_txt = c.reason or "Monitoring only. Choose a mode to manage IPv4 connections."
        if self._legacy:
            hint_txt = "Previous version running. Reset and exit that copy before switching, then click Refresh."
        elif c.recovery.error or (c.recovery.data and not c._session):
            hint_txt = "Recovery pending. Use Emergency restore before switching."
        elif c._quota_blocked:
            hint_txt = "Wi-Fi budget reached. Wi-Fi proxy streams are paused. Direct apps can still use data."
        if self._busy:
            hint_txt = "Checking network settings…"
        percent = c.config.ethernet_weight
        if c.config.balance_policy == "adaptive":
            percent = c.adaptive_weight
        elif c.config.balance_policy == "round_robin":
            percent = 50
        if c._quota_blocked:
            percent = 100
        if not getattr(self, "_pending_weight", None):
            self._set_if_changed("split", percent, lambda: (
                self.weight_lbl.configure(text=self._weight_text(percent)), self.split_bar.set_data(percent, t),
                self.weight_slider.set(percent)))
        self._set_if_changed("mode_hint", hint_txt, lambda txt=hint_txt: self.mode_hint_lbl.configure(text=txt))

        # Proxy Tab Endpoints & Stats
        p_pill = ("● Running", t.ok_bg, t.ok_color) if self.controller.proxy.is_running else ("Stopped", t.bg_well, t.text_muted)
        self._set_if_changed(
            "proxy_pill",
            p_pill,
            lambda st=p_pill: self.proxy_status_pill.configure(text=st[0], fg_color=st[1], text_color=st[2]),
        )

        for row in self.endpoint_rows:
            ekey = str(row["key"])
            addr = self._get_endpoint_address(ekey)
            self._set_if_changed(
                f"ep_{ekey}",
                addr,
                lambda lbl=row["addr_lbl"], a=addr: lbl.configure(text=a),
            )

        e_st = stats.get("ethernet")
        w_st = stats.get("wifi")
        if e_st and w_st:
            p_stats_txt = (
                f"Proxy Traffic Counters\n"
                f"Ethernet: {e_st.active_connections:>2} active · {e_st.total_connections:>4} total · "
                f"↑ {format_bytes(e_st.bytes_sent)} / ↓ {format_bytes(e_st.bytes_recv)}\n"
                f"Wi-Fi:    {w_st.active_connections:>2} active · {w_st.total_connections:>4} total · "
                f"↑ {format_bytes(w_st.bytes_sent)} / ↓ {format_bytes(w_st.bytes_recv)}"
            )
            self._set_if_changed(
                "proxy_stats",
                p_stats_txt,
                lambda txt=p_stats_txt: self.proxy_stats_lbl.configure(text=txt),
            )

    def _on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._set_mode_controls_enabled(False)
        self.view_title_lbl.configure(text="Restoring settings…")
        if not self._busy:
            self._finish_close()
