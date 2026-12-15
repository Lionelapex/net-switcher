"""Bespoke multi-theme desktop console GUI for NetSwitcher."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Dict, List, Optional

import customtkinter as ctk

from .adapters import AdapterInfo, relaunch_as_admin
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
}
POLICY_KEY_TO_DISPLAY = {v: k for k, v in POLICY_DISPLAY_TO_KEY.items()}

POLICY_HELP_TEXT = {
    "sticky_host": (
        "Best for everyday use: keeps each website on one connection so your logins, "
        "shopping carts, and streams don't get disconnected."
    ),
    "weighted": (
        "Splits new connections according to the percentage slider below "
        "(for example, 70% cable / 30% Wi-Fi)."
    ),
    "round_robin": (
        "Takes turns sending every new connection to Ethernet, then Wi-Fi. "
        "Useful for multi-part downloads, though some websites may ask you to log in again."
    ),
}

STRATEGY_HELP_TEXT = {
    "metric": (
        "Fast Metric: Switches almost instantly while keeping your other connection "
        "quietly on standby in case you need it."
    ),
    "strict": (
        "Strict Disable: Completely turns off the other network adapter so every open "
        "app is forced to move onto your chosen connection."
    ),
}


class SparklineCanvas(tk.Canvas):
    """Custom smooth filled area sparkline for live NIC throughput."""

    def __init__(self, parent, height: int = 76, **kwargs) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0, **kwargs)
        self._values: List[float] = [0.0] * 45
        self._line_color = "#38BDF8"
        self._fill_color = "#122B3B"
        self._grid_color = "#1E2433"
        self._bg_color = "#0D1017"
        self._text_color = "#64748B"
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
        self._values = list(values) if values else [0.0, 0.0]
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 120)
        h = max(self.winfo_height(), 60)
        pad_top = 10
        pad_bottom = 8
        plot_h = max(10, h - pad_top - pad_bottom)

        # Horizontal subtle guide lines
        for frac in (0.25, 0.5, 0.75, 1.0):
            y = pad_top + plot_h * frac
            self.create_line(0, y, w, y, fill=self._grid_color, width=1)

        vals = self._values
        if len(vals) < 2:
            return
        max_val = max(max(vals), 5.0)
        scale_top = max_val * 1.15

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

        # Scale label in top-right
        scale_txt = f"scale {format_mbps(scale_top)}"
        self.create_text(
            w - 6,
            4,
            text=scale_txt,
            anchor="ne",
            fill=self._text_color,
            font=("Consolas", 8),
        )


class SignalFlowCanvas(tk.Canvas):
    """Animated live dual-link routing visualizer."""

    def __init__(self, parent, height: int = 114, **kwargs) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0, **kwargs)
        self._theme: ThemePalette = get_theme("obsidian_amber")
        self._mode: str = MODE_DEFAULT
        self._eth_up: bool = False
        self._wifi_up: bool = False
        self._eth_speed: str = "0 Mbps"
        self._wifi_speed: str = "0 Mbps"
        self._total_speed: str = "0 Mbps"
        self._phase: float = 0.0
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
        self.configure(bg=theme.bg_card)
        self.redraw()

    def _draw_pill(self, x1: float, y1: float, x2: float, y2: float, fill: str, outline: str, width: int = 2) -> None:
        r = min((y2 - y1) / 2.0, 12.0)
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        self.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=width)

    def _draw_pulse(self, p0, p1, p2, color: str, offset: float) -> None:
        t = (self._phase + offset) % 1.0
        # Quadratic bezier interpolation
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        self.create_oval(x - 4, y - 4, x + 4, y + 4, fill=color, outline="")

    def redraw(self) -> None:
        self.delete("all")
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
            active_g = getattr(self, "_gaming_active_link", None)
            if active_g == "ethernet":
                wifi_active = False
            elif active_g == "wifi":
                eth_active = False

        left_x1, left_x2 = 16, 178
        eth_y = h * 0.28
        wifi_y = h * 0.72
        hub_x = w * 0.52
        hub_y = h * 0.50
        out_x1, out_x2 = w - 182, w - 16

        # Paths from Ethernet & Wi-Fi to Hub
        hub_half_w = 74
        e_p0, e_p1, e_p2 = (left_x2, eth_y), ((left_x2 + hub_x) * 0.54, eth_y), (hub_x - hub_half_w, hub_y)
        w_p0, w_p1, w_p2 = (left_x2, wifi_y), ((left_x2 + hub_x) * 0.54, wifi_y), (hub_x - hub_half_w, hub_y)

        self.create_line(
            e_p0[0], e_p0[1], e_p1[0], e_p1[1], e_p2[0], e_p2[1],
            smooth=True,
            fill=t.eth_color if eth_active else t.border,
            width=3 if eth_active else 1.5,
            dash=() if eth_active else (4, 4),
        )
        self.create_line(
            w_p0[0], w_p0[1], w_p1[0], w_p1[1], w_p2[0], w_p2[1],
            smooth=True,
            fill=t.wifi_color if wifi_active else t.border,
            width=3 if wifi_active else 1.5,
            dash=() if wifi_active else (4, 4),
        )

        # Outbound path from Hub to Internet
        out_active = eth_active or wifi_active
        out_color = (
            t.combined_color
            if self._mode == MODE_COMBINED
            else (t.eth_color if eth_active and not wifi_active else (t.wifi_color if wifi_active and not eth_active else t.accent))
        )
        self.create_line(
            hub_x + hub_half_w, hub_y, out_x1, hub_y,
            fill=out_color if out_active else t.border,
            width=3 if out_active else 1.5,
            dash=() if out_active else (4, 4),
        )

        # Animated signal dots along active links
        if eth_active:
            self._draw_pulse(e_p0, e_p1, e_p2, t.eth_color, 0.0)
            self._draw_pulse(e_p0, e_p1, e_p2, t.eth_color, 0.5)
        if wifi_active:
            self._draw_pulse(w_p0, w_p1, w_p2, t.wifi_color, 0.25)
            self._draw_pulse(w_p0, w_p1, w_p2, t.wifi_color, 0.75)
        if out_active:
            for off in (0.0, 0.5):
                frac = (self._phase + off) % 1.0
                px = (hub_x + hub_half_w) + (out_x1 - (hub_x + hub_half_w)) * frac
                self.create_oval(px - 4, hub_y - 4, px + 4, hub_y + 4, fill=out_color, outline="")

        # Left node: Ethernet
        self._draw_pill(
            left_x1, eth_y - 19, left_x2, eth_y + 19,
            fill=t.bg_well,
            outline=t.eth_color if eth_active else t.border,
            width=2 if eth_active else 1,
        )
        self.create_oval(left_x1 + 12, eth_y - 4, left_x1 + 20, eth_y + 4, fill=t.eth_color if self._eth_up else t.text_muted, outline="")
        self.create_text(left_x1 + 28, eth_y - 6, text="ETHERNET", anchor="w", fill=t.text_primary, font=("Segoe UI Semibold", 9))
        self.create_text(left_x1 + 28, eth_y + 8, text=f"↓ {self._eth_speed}", anchor="w", fill=t.text_muted, font=("Consolas", 8))

        # Left node: Wi-Fi
        self._draw_pill(
            left_x1, wifi_y - 19, left_x2, wifi_y + 19,
            fill=t.bg_well,
            outline=t.wifi_color if wifi_active else t.border,
            width=2 if wifi_active else 1,
        )
        self.create_oval(left_x1 + 12, wifi_y - 4, left_x1 + 20, wifi_y + 4, fill=t.wifi_color if self._wifi_up else t.text_muted, outline="")
        self.create_text(left_x1 + 28, wifi_y - 6, text="WI-FI / LTE", anchor="w", fill=t.text_primary, font=("Segoe UI Semibold", 9))
        self.create_text(left_x1 + 28, wifi_y + 8, text=f"↓ {self._wifi_speed}", anchor="w", fill=t.text_muted, font=("Consolas", 8))

        # Center Hub: Route Engine
        hub_label = {
            MODE_ETHERNET: "DIRECT ETH",
            MODE_WIFI: "DIRECT WI-FI",
            MODE_COMBINED: "LOAD BALANCE",
            MODE_GAMING: "GAMING STABLE",
            MODE_DEFAULT: "OS DEFAULT",
        }.get(self._mode, "ROUTER")
        self._draw_pill(
            hub_x - hub_half_w, hub_y - 25, hub_x + hub_half_w, hub_y + 25,
            fill=t.bg_well,
            outline=out_color if out_active else t.border_strong,
            width=2,
        )
        self.create_text(hub_x, hub_y - 6, text=hub_label, fill=out_color if out_active else t.text_secondary, font=("Segoe UI Bold", 9))
        self.create_text(
            hub_x,
            hub_y + 9,
            text="PROXY ACTIVE" if self._mode == MODE_COMBINED else "KERNEL ROUTE",
            fill=t.text_muted,
            font=("Consolas", 7),
        )

        # Right node: Internet Output
        self._draw_pill(
            out_x1, hub_y - 22, out_x2, hub_y + 22,
            fill=t.bg_well,
            outline=out_color if out_active else t.border,
            width=2 if out_active else 1,
        )
        self.create_text((out_x1 + out_x2) / 2, hub_y - 7, text="TOTAL THROUGHPUT", fill=t.text_muted, font=("Segoe UI Semibold", 7))
        self.create_text((out_x1 + out_x2) / 2, hub_y + 8, text=f"↓ {self._total_speed}", fill=t.text_primary, font=("Consolas", 11, "bold"))


class SplitBarCanvas(tk.Canvas):
    """Visual split proportion bar for Ethernet vs Wi-Fi weight."""

    def __init__(self, parent, height: int = 24, **kwargs) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0, **kwargs)
        self._eth_pct = 50
        self._theme = get_theme("obsidian_amber")
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_data(self, eth_pct: int, theme: ThemePalette) -> None:
        self._eth_pct = max(0, min(100, int(eth_pct)))
        self._theme = theme
        self.configure(bg=theme.bg_card)
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 120)
        h = max(self.winfo_height(), 20)
        split_x = w * (self._eth_pct / 100.0)
        t = self._theme
        if self._eth_pct > 0:
            self.create_rectangle(0, 2, split_x, h - 2, fill=t.eth_color, outline="")
        if self._eth_pct < 100:
            self.create_rectangle(split_x, 2, w, h - 2, fill=t.wifi_color, outline="")
        if 0 < self._eth_pct < 100:
            self.create_line(split_x, 0, split_x, h, fill=t.bg_card, width=3)


class NetSwitcherApp(ctk.CTk):
    """Main bespoke Windows desktop console for NetSwitcher."""

    def __init__(self, controller: NetSwitcherController) -> None:
        super().__init__()
        self.controller = controller
        self.theme: ThemePalette = get_theme(self.controller.config.theme)
        self._log_queue: queue.Queue[str] = queue.Queue()
        self._dirty_state = threading.Event()
        self._busy = False
        self._active_tab = "overview"
        self._anim_phase = 0.0

        self.controller._on_log = self._enqueue_log
        self.controller._on_state_change = self._mark_dirty

        ctk.set_appearance_mode(self.theme.appearance)

        self.title("NetSwitcher")
        self.geometry("1080x790")
        self.minsize(960, 720)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._apply_window_icon()

        self._build_ui()
        self._apply_theme_colors()

        threading.Thread(target=self._initial_start, daemon=True).start()
        self.after(120, self._poll_updates)

    def _apply_window_icon(self) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        ico_path = base / "assets" / "NetSwitcher.ico"
        if ico_path.exists():
            try:
                self.iconbitmap(str(ico_path))
            except Exception:
                pass

    def _enqueue_log(self, line: str) -> None:
        self._log_queue.put(line)

    def _mark_dirty(self) -> None:
        self._dirty_state.set()

    def _initial_start(self) -> None:
        try:
            self.controller.start_background_services()
            self.controller.log("NetSwitcher console online. Select a routing mode on the left.")
        except Exception as exc:
            self.controller.log(f"Adapter discovery failed: {exc}")
        self._mark_dirty()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ==================== LEFT SIDEBAR ====================
        self.sidebar = ctk.CTkFrame(self, width=236, corner_radius=0, border_width=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar.grid_rowconfigure(9, weight=1)

        # Brand Header
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, padx=18, pady=(20, 14), sticky="ew")
        self.brand_title = ctk.CTkLabel(
            brand,
            text="NETSWITCHER",
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
        )
        self.brand_title.pack(anchor="w")
        self.brand_sub = ctk.CTkLabel(
            brand,
            text="DUAL-LINK CONSOLE",
            font=ctk.CTkFont(family="Consolas", size=10),
        )
        self.brand_sub.pack(anchor="w", pady=(1, 0))

        # Section: Quick Mode Switcher
        self.lbl_sec_mode = ctk.CTkLabel(
            self.sidebar,
            text="ROUTING MODE",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_sec_mode.grid(row=1, column=0, padx=18, pady=(6, 6), sticky="w")

        self.mode_buttons: Dict[str, ctk.CTkButton] = {}
        mode_defs = [
            (MODE_GAMING, "Gaming Stability (Auto)\nAuto-picks steadier, low-lag link"),
            (MODE_ETHERNET, "Ethernet Only\nCable only • full native speed"),
            (MODE_WIFI, "Wi-Fi / LTE Only\nWireless or mobile hotspot"),
            (MODE_COMBINED, "Combined Links\nShare apps across both links"),
        ]
        for idx, (m_key, m_label) in enumerate(mode_defs, start=2):
            btn = ctk.CTkButton(
                self.sidebar,
                text=m_label,
                height=50,
                corner_radius=10,
                border_width=1,
                anchor="w",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                command=lambda k=m_key: self._switch_mode_async(k),
            )
            btn.grid(row=idx, column=0, padx=14, pady=3, sticky="ew")
            self.mode_buttons[m_key] = btn

        # Section: Navigation Views
        self.lbl_sec_views = ctk.CTkLabel(
            self.sidebar,
            text="WORKSPACE",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_sec_views.grid(row=6, column=0, padx=18, pady=(14, 6), sticky="w")

        nav_holder = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_holder.grid(row=7, column=0, padx=14, sticky="ew")
        nav_holder.grid_columnconfigure(0, weight=1)

        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        for row_i, (tab_key, tab_text) in enumerate(
            [
                ("overview", "Overview & Telemetry"),
                ("proxy", "Proxy & App Splitting"),
                ("logs", "Activity Log"),
            ]
        ):
            nbtn = ctk.CTkButton(
                nav_holder,
                text=tab_text,
                height=34,
                corner_radius=8,
                anchor="w",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                command=lambda tk_key=tab_key: self._select_tab(tk_key),
            )
            nbtn.grid(row=row_i, column=0, pady=2, sticky="ew")
            self.nav_buttons[tab_key] = nbtn

        # Bottom Dock: Theme Picker + Reset Defaults
        bottom_dock = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_dock.grid(row=10, column=0, padx=14, pady=(10, 16), sticky="sew")
        bottom_dock.grid_columnconfigure(0, weight=1)

        self.lbl_theme = ctk.CTkLabel(
            bottom_dock,
            text="COLOR THEME",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_theme.grid(row=0, column=0, padx=4, pady=(0, 4), sticky="w")

        self.theme_var = tk.StringVar(value=self.theme.name)
        self.theme_menu = ctk.CTkOptionMenu(
            bottom_dock,
            values=[p.name for p in THEMES.values()],
            variable=self.theme_var,
            height=32,
            corner_radius=8,
            command=self._on_theme_changed,
        )
        self.theme_menu.grid(row=1, column=0, pady=(0, 10), sticky="ew")

        self.reset_btn = ctk.CTkButton(
            bottom_dock,
            text="Reset Windows Defaults",
            height=34,
            corner_radius=8,
            border_width=1,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            command=lambda: self._switch_mode_async(MODE_DEFAULT),
        )
        self.reset_btn.grid(row=2, column=0, sticky="ew")

        self.reset_help_lbl = ctk.CTkLabel(
            bottom_dock,
            text="Undoes all changes & lets Windows choose automatically.",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=196,
            justify="left",
            anchor="w",
        )
        self.reset_help_lbl.grid(row=3, column=0, padx=2, pady=(4, 0), sticky="w")

        # ==================== MAIN WORKSPACE ====================
        self.main_area = ctk.CTkFrame(self, corner_radius=0, border_width=0)
        self.main_area.grid(row=0, column=1, sticky="nsew")
        self.main_area.grid_columnconfigure(0, weight=1)
        self.main_area.grid_rowconfigure(1, weight=1)

        # Top Bar
        self.topbar = ctk.CTkFrame(self.main_area, height=58, corner_radius=0, border_width=0)
        self.topbar.grid(row=0, column=0, padx=22, pady=(16, 8), sticky="ew")
        self.topbar.grid_columnconfigure(1, weight=1)

        self.view_title_lbl = ctk.CTkLabel(
            self.topbar,
            text="Overview & Live Telemetry",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
        )
        self.view_title_lbl.grid(row=0, column=0, sticky="w")

        top_right = ctk.CTkFrame(self.topbar, fg_color="transparent")
        top_right.grid(row=0, column=2, sticky="e")

        self.priv_badge = ctk.CTkLabel(
            top_right,
            text="ADMIN",
            corner_radius=6,
            padx=10,
            pady=4,
            font=ctk.CTkFont(family="Consolas", size=10, weight="bold"),
        )
        self.priv_badge.pack(side="left", padx=(0, 8))

        self.relaunch_btn: Optional[ctk.CTkButton] = None
        if not self.controller.has_privileges() and not self.controller.demo_mode:
            self.relaunch_btn = ctk.CTkButton(
                top_right,
                text="Relaunch as Admin",
                width=126,
                height=30,
                corner_radius=8,
                command=self._on_relaunch_admin,
            )
            self.relaunch_btn.pack(side="left", padx=(0, 8))

        self.refresh_btn = ctk.CTkButton(
            top_right,
            text="Refresh",
            width=86,
            height=30,
            corner_radius=8,
            border_width=1,
            command=self._on_refresh_clicked,
        )
        self.refresh_btn.pack(side="left")

        # Tab Container
        self.content_stack = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.content_stack.grid(row=1, column=0, padx=22, pady=(4, 18), sticky="nsew")
        self.content_stack.grid_columnconfigure(0, weight=1)
        self.content_stack.grid_rowconfigure(0, weight=1)

        self.tab_frames: Dict[str, ctk.CTkFrame] = {}
        self._build_overview_tab()
        self._build_proxy_tab()
        self._build_logs_tab()

        self._select_tab("overview")

    def _build_overview_tab(self) -> None:
        frame = ctk.CTkFrame(self.content_stack, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        self.tab_frames["overview"] = frame

        # 1. Live Signal Flow Visualizer Card
        self.flow_card = ctk.CTkFrame(frame, corner_radius=12, border_width=1)
        self.flow_card.grid(row=0, column=0, pady=(0, 12), sticky="ew")
        self.flow_card.grid_columnconfigure(0, weight=1)

        self.flow_canvas = SignalFlowCanvas(self.flow_card, height=112)
        self.flow_canvas.grid(row=0, column=0, padx=10, pady=8, sticky="ew")

        # 2. Side-by-Side Telemetry Cards
        cards = ctk.CTkFrame(frame, fg_color="transparent")
        cards.grid(row=1, column=0, pady=(0, 12), sticky="nsew")
        cards.grid_columnconfigure((0, 1), weight=1, uniform="nic_cards")
        cards.grid_rowconfigure(0, weight=1)

        self.eth_card = self._build_nic_card(cards, "ETHERNET", "ethernet", col=0)
        self.wifi_card = self._build_nic_card(cards, "WI-FI / LTE", "wifi", col=1)

        # 3. Quick Controls Strip
        self.controls_card = ctk.CTkFrame(frame, corner_radius=12, border_width=1)
        self.controls_card.grid(row=2, column=0, sticky="ew")
        self.controls_card.grid_columnconfigure((0, 1), weight=1, uniform="ctrl_cols")

        left_ctrl = ctk.CTkFrame(self.controls_card, fg_color="transparent")
        left_ctrl.grid(row=0, column=0, padx=(16, 10), pady=12, sticky="nsew")

        self.lbl_method = ctk.CTkLabel(
            left_ctrl,
            text="HOW SWITCHING WORKS",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_method.pack(anchor="w", pady=(0, 4))

        self.strategy_var = tk.StringVar(
            value="Fast Metric" if self.controller.config.switch_strategy == "metric" else "Strict Disable"
        )
        self.strategy_seg = ctk.CTkSegmentedButton(
            left_ctrl,
            values=["Fast Metric", "Strict Disable"],
            variable=self.strategy_var,
            command=self._on_strategy_changed,
        )
        self.strategy_seg.pack(anchor="w")

        self.strategy_help_lbl = ctk.CTkLabel(
            left_ctrl,
            text=STRATEGY_HELP_TEXT.get(self.controller.config.switch_strategy, STRATEGY_HELP_TEXT["metric"]),
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=360,
            justify="left",
            anchor="w",
        )
        self.strategy_help_lbl.pack(anchor="w", pady=(6, 0))

        right_ctrl = ctk.CTkFrame(self.controls_card, fg_color="transparent")
        right_ctrl.grid(row=0, column=1, padx=(10, 16), pady=12, sticky="nsew")

        self.lbl_backup = ctk.CTkLabel(
            right_ctrl,
            text="AUTOMATIC BACKUP",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
        )
        self.lbl_backup.pack(anchor="w", pady=(0, 4))

        self.failover_var = tk.BooleanVar(value=self.controller.config.auto_failover)
        self.failover_switch = ctk.CTkSwitch(
            right_ctrl,
            text="Auto-switch if my active internet drops",
            variable=self.failover_var,
            command=self._on_failover_toggled,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.failover_switch.pack(anchor="w")

        self.failover_help_lbl = ctk.CTkLabel(
            right_ctrl,
            text="Watches both connections in the background. If your main internet goes down, it automatically switches to your backup.",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=360,
            justify="left",
            anchor="w",
        )
        self.failover_help_lbl.pack(anchor="w", pady=(6, 0))

        self.mode_hint_lbl = ctk.CTkLabel(
            self.controls_card,
            text="Direct OS routing — zero overhead, full native hardware speed.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            anchor="w",
        )
        self.mode_hint_lbl.grid(row=1, column=0, columnspan=2, padx=16, pady=(0, 10), sticky="ew")

    def _build_nic_card(self, parent: ctk.CTkFrame, title: str, key: str, col: int) -> Dict[str, object]:
        card = ctk.CTkFrame(parent, corner_radius=12, border_width=1)
        padx = (0, 6) if col == 0 else (6, 0)
        card.grid(row=0, column=col, padx=padx, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(3, weight=1)

        # Header row: accent bar + title + status pill
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, padx=16, pady=(14, 6), sticky="ew")
        head.grid_columnconfigure(1, weight=1)

        accent_dot = ctk.CTkLabel(head, text="●", font=ctk.CTkFont(size=14))
        accent_dot.grid(row=0, column=0, padx=(0, 6))

        title_lbl = ctk.CTkLabel(
            head,
            text=title,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        title_lbl.grid(row=0, column=1, sticky="w")

        status_pill = ctk.CTkLabel(
            head,
            text="CHECKING",
            corner_radius=6,
            padx=9,
            pady=2,
            font=ctk.CTkFont(family="Consolas", size=10, weight="bold"),
        )
        status_pill.grid(row=0, column=2, sticky="e")

        # Adapter picker
        var = tk.StringVar(value="(None)")
        dropdown = ctk.CTkOptionMenu(
            card,
            values=["(None)"],
            variable=var,
            height=30,
            corner_radius=8,
            command=lambda _v, k=key: self._on_adapter_selected(k),
        )
        dropdown.grid(row=1, column=0, padx=16, pady=(2, 10), sticky="ew")

        # Big Speed Readout Row
        speed_row = ctk.CTkFrame(card, fg_color="transparent")
        speed_row.grid(row=2, column=0, padx=16, pady=(0, 6), sticky="ew")
        speed_row.grid_columnconfigure(1, weight=1)

        down_lbl = ctk.CTkLabel(
            speed_row,
            text="↓ 0.00 Mbps",
            font=ctk.CTkFont(family="Consolas", size=22, weight="bold"),
        )
        down_lbl.grid(row=0, column=0, sticky="w")

        up_peak_lbl = ctk.CTkLabel(
            speed_row,
            text="↑ 0.00 Mbps\nPeak 0.00 Mbps",
            font=ctk.CTkFont(family="Consolas", size=10),
            justify="right",
        )
        up_peak_lbl.grid(row=0, column=1, sticky="e")

        # Live Sparkline
        spark_box = ctk.CTkFrame(card, corner_radius=8, border_width=1)
        spark_box.grid(row=3, column=0, padx=16, pady=(2, 10), sticky="nsew")
        spark_box.grid_columnconfigure(0, weight=1)
        spark_box.grid_rowconfigure(0, weight=1)

        spark = SparklineCanvas(spark_box, height=78)
        spark.grid(row=0, column=0, padx=4, pady=4, sticky="nsew")

        # Metadata Footer
        meta_box = ctk.CTkFrame(card, corner_radius=8)
        meta_box.grid(row=4, column=0, padx=16, pady=(0, 14), sticky="ew")
        meta_box.grid_columnconfigure((0, 1), weight=1)

        meta_left = ctk.CTkLabel(
            meta_box,
            text="IP: —\nRouter: —",
            font=ctk.CTkFont(family="Consolas", size=10),
            justify="left",
            anchor="w",
        )
        meta_left.grid(row=0, column=0, padx=10, pady=8, sticky="w")

        meta_right = ctk.CTkLabel(
            meta_box,
            text="Priority: —\nMax Link: —",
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

        # Left Card: Load-Balancing Configuration
        self.proxy_cfg_card = ctk.CTkFrame(frame, corner_radius=12, border_width=1)
        self.proxy_cfg_card.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        self.proxy_cfg_card.grid_columnconfigure(0, weight=1)

        self.lbl_p_cfg = ctk.CTkLabel(
            self.proxy_cfg_card,
            text="COMBINED MODE SETTINGS",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.lbl_p_cfg.grid(row=0, column=0, padx=18, pady=(16, 2), sticky="w")

        self.lbl_p_intro = ctk.CTkLabel(
            self.proxy_cfg_card,
            text="Controls how Combined Mode shares your internet traffic between Ethernet and Wi-Fi.",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=350,
            justify="left",
            anchor="w",
        )
        self.lbl_p_intro.grid(row=1, column=0, padx=18, pady=(0, 12), sticky="w")

        self.lbl_policy = ctk.CTkLabel(
            self.proxy_cfg_card,
            text="How should websites & connections be divided?",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.lbl_policy.grid(row=2, column=0, padx=18, pady=(2, 4), sticky="w")

        self.policy_var = tk.StringVar(
            value=POLICY_KEY_TO_DISPLAY.get(
                self.controller.config.balance_policy, "Sticky by Host (Recommended)"
            )
        )
        self.policy_menu = ctk.CTkOptionMenu(
            self.proxy_cfg_card,
            values=list(POLICY_DISPLAY_TO_KEY.keys()),
            variable=self.policy_var,
            height=34,
            corner_radius=8,
            command=self._on_policy_changed,
        )
        self.policy_menu.grid(row=3, column=0, padx=18, pady=(0, 6), sticky="ew")

        self.policy_help_lbl = ctk.CTkLabel(
            self.proxy_cfg_card,
            text=POLICY_HELP_TEXT.get(self.controller.config.balance_policy, POLICY_HELP_TEXT["sticky_host"]),
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=350,
            justify="left",
            anchor="w",
        )
        self.policy_help_lbl.grid(row=4, column=0, padx=18, pady=(0, 14), sticky="w")

        self.weight_lbl = ctk.CTkLabel(
            self.proxy_cfg_card,
            text=self._weight_text(self.controller.config.ethernet_weight),
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.weight_lbl.grid(row=5, column=0, padx=18, pady=(2, 6), sticky="w")

        self.split_bar = SplitBarCanvas(self.proxy_cfg_card, height=18)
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
            wraplength=350,
            justify="left",
            anchor="w",
        )
        self.weight_help_lbl.grid(row=8, column=0, padx=18, pady=(0, 16), sticky="w")

        self.sys_proxy_var = tk.BooleanVar(value=self.controller.config.apply_system_proxy)
        self.sys_proxy_switch = ctk.CTkSwitch(
            self.proxy_cfg_card,
            text="Use Combined Mode automatically in web browsers",
            variable=self.sys_proxy_var,
            command=self._on_sys_proxy_toggled,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.sys_proxy_switch.grid(row=9, column=0, padx=18, pady=(4, 4), sticky="w")

        self.proxy_explain_lbl = ctk.CTkLabel(
            self.proxy_cfg_card,
            text=(
                "Turns on the Windows System Proxy for Chrome, Edge, and Windows apps while Combined Mode is active. "
                "Automatically restores your original Windows settings when you switch modes or close NetSwitcher."
            ),
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=350,
            justify="left",
            anchor="w",
        )
        self.proxy_explain_lbl.grid(row=10, column=0, padx=18, pady=(2, 16), sticky="w")

        # Right Card: Proxy Endpoints + Live Proxy Counters
        self.proxy_ep_card = ctk.CTkFrame(frame, corner_radius=12, border_width=1)
        self.proxy_ep_card.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
        self.proxy_ep_card.grid_columnconfigure(0, weight=1)

        ep_head = ctk.CTkFrame(self.proxy_ep_card, fg_color="transparent")
        ep_head.grid(row=0, column=0, padx=18, pady=(16, 2), sticky="ew")
        ep_head.grid_columnconfigure(0, weight=1)

        self.lbl_p_ep = ctk.CTkLabel(
            ep_head,
            text="APP ROUTING ADDRESSES (OPTIONAL)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.lbl_p_ep.grid(row=0, column=0, sticky="w")

        self.proxy_status_pill = ctk.CTkLabel(
            ep_head,
            text="STOPPED",
            corner_radius=6,
            padx=9,
            pady=2,
            font=ctk.CTkFont(family="Consolas", size=10, weight="bold"),
        )
        self.proxy_status_pill.grid(row=0, column=1, sticky="e")

        self.lbl_ep_intro = ctk.CTkLabel(
            self.proxy_ep_card,
            text="Paste an address below into any app's Proxy setting to control exactly which connection that app uses:",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            wraplength=350,
            justify="left",
            anchor="w",
        )
        self.lbl_ep_intro.grid(row=1, column=0, padx=18, pady=(0, 8), sticky="w")

        self.endpoint_rows: List[Dict[str, object]] = []
        ep_defs = [
            ("http", "Shared Web (HTTP/S)", "Spreads websites & downloads across both links"),
            ("socks", "Shared Apps (SOCKS5)", "For download managers & apps that support SOCKS5"),
            ("eth_pin", "Lock App -> Ethernet", "Forces a specific app to use only your cable"),
            ("wifi_pin", "Lock App -> Wi-Fi / LTE", "Forces a specific app onto Wi-Fi (keeps cable free)"),
        ]
        for idx, (ekey, ename, edesc) in enumerate(ep_defs, start=2):
            box = ctk.CTkFrame(self.proxy_ep_card, corner_radius=9, border_width=1)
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
                text="127.0.0.1:—",
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            )
            addr_lbl.grid(row=0, column=1, padx=(4, 8), pady=(8, 0), sticky="e")

            copy_btn = ctk.CTkButton(
                box,
                text="Copy",
                width=54,
                height=26,
                corner_radius=6,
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

        self.proxy_stats_box = ctk.CTkFrame(self.proxy_ep_card, corner_radius=9)
        self.proxy_stats_box.grid(row=6, column=0, padx=18, pady=(10, 16), sticky="ew")
        self.proxy_stats_box.grid_columnconfigure(0, weight=1)

        self.proxy_stats_lbl = ctk.CTkLabel(
            self.proxy_stats_box,
            text="Proxy traffic counters:\nEthernet: 0 active • 0 total • ↑ 0 B / ↓ 0 B\nWi-Fi:    0 active • 0 total • ↑ 0 B / ↓ 0 B",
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

        self.log_card = ctk.CTkFrame(frame, corner_radius=12, border_width=1)
        self.log_card.grid(row=0, column=0, sticky="nsew")
        self.log_card.grid_columnconfigure(0, weight=1)
        self.log_card.grid_rowconfigure(1, weight=1)

        lhead = ctk.CTkFrame(self.log_card, fg_color="transparent")
        lhead.grid(row=0, column=0, padx=16, pady=(12, 6), sticky="ew")
        lhead.grid_columnconfigure(0, weight=1)

        self.lbl_log_hdr = ctk.CTkLabel(
            lhead,
            text="SYSTEM & ROUTING EVENTS",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        )
        self.lbl_log_hdr.grid(row=0, column=0, sticky="w")

        self.lbl_log_sub = ctk.CTkLabel(
            lhead,
            text="A live record of every connection switch, automatic backup failover, and proxy change.",
            font=ctk.CTkFont(family="Segoe UI", size=10),
        )
        self.lbl_log_sub.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.clear_log_btn = ctk.CTkButton(
            lhead,
            text="Clear Log",
            width=84,
            height=28,
            corner_radius=6,
            border_width=1,
            command=self._clear_log,
        )
        self.clear_log_btn.grid(row=0, column=1, rowspan=2, sticky="e")

        self.log_box = ctk.CTkTextbox(
            self.log_card,
            font=ctk.CTkFont(family="Consolas", size=11),
            corner_radius=8,
            state="disabled",
        )
        self.log_box.grid(row=1, column=0, padx=14, pady=(4, 14), sticky="nsew")

    # ------------------------------------------------------------------
    # Theme Application
    # ------------------------------------------------------------------
    def _apply_theme_colors(self) -> None:
        t = self.theme
        ctk.set_appearance_mode(t.appearance)
        self.configure(fg_color=t.bg_app)
        self.sidebar.configure(fg_color=t.bg_sidebar)
        self.main_area.configure(fg_color=t.bg_app)
        self.topbar.configure(fg_color=t.bg_app)

        self.brand_title.configure(text_color=t.accent)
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

        # Privilege badge
        if self.controller.demo_mode:
            self.priv_badge.configure(text="DEMO MODE", fg_color=t.combined_color, text_color=t.accent_fg)
        elif self.controller.has_privileges():
            self.priv_badge.configure(text="ADMINISTRATOR", fg_color=t.ok_color, text_color="#05140A")
        else:
            self.priv_badge.configure(text="LIMITED", fg_color=t.warn_color, text_color="#1A1002")
        if self.relaunch_btn is not None:
            self.relaunch_btn.configure(fg_color=t.warn_color, hover_color=t.accent_hover, text_color="#1A1002")

        # Cards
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
            c["down_lbl"].configure(text_color=accent)
            c["up_peak_lbl"].configure(text_color=t.text_muted)
            c["spark_box"].configure(fg_color=t.bg_well, border_color=t.border)
            c["spark"].set_style(t.bg_well, accent, fill, t.grid_line, t.text_muted)
            c["meta_box"].configure(fg_color=t.bg_well)
            c["meta_left"].configure(text_color=t.text_secondary)
            c["meta_right"].configure(text_color=t.text_secondary)

        # Overview controls
        self.strategy_seg.configure(
            fg_color=t.bg_well,
            selected_color=t.accent,
            selected_hover_color=t.accent_hover,
            unselected_color=t.bg_well,
            unselected_hover_color=t.bg_hover,
            text_color=t.text_primary,
        )
        self.failover_switch.configure(progress_color=t.accent, text_color=t.text_primary)
        self.mode_hint_lbl.configure(text_color=t.text_muted)

        # Proxy tab
        self.lbl_p_cfg.configure(text_color=t.accent)
        self.lbl_p_ep.configure(text_color=t.accent)
        self.lbl_policy.configure(text_color=t.text_secondary)
        self.policy_menu.configure(
            fg_color=t.bg_well,
            button_color=t.bg_hover,
            button_hover_color=t.border_strong,
            text_color=t.text_primary,
        )
        self.weight_lbl.configure(text_color=t.text_primary)
        self.weight_slider.configure(progress_color=t.eth_color, button_color=t.accent, button_hover_color=t.accent_hover)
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
            row["copy_btn"].configure(fg_color=t.bg_hover, hover_color=t.border_strong, text_color=t.text_primary)

        # Logs tab
        self.lbl_log_hdr.configure(text_color=t.accent)
        self.clear_log_btn.configure(
            fg_color=t.bg_well,
            hover_color=t.bg_hover,
            border_color=t.border_strong,
            text_color=t.text_primary,
        )
        self.log_box.configure(fg_color=t.bg_well, text_color=t.text_secondary)

        self._refresh_nav_styles()
        self._render_state()

    def _select_tab(self, tab_key: str) -> None:
        self._active_tab = tab_key
        titles = {
            "overview": "Overview & Live Telemetry",
            "proxy": "Combined Proxy & App Splitting",
            "logs": "Activity Log",
        }
        self.view_title_lbl.configure(text=titles.get(tab_key, "NetSwitcher"))
        self.tab_frames[tab_key].tkraise()
        self._refresh_nav_styles()

    def _refresh_nav_styles(self) -> None:
        t = self.theme
        for key, btn in self.nav_buttons.items():
            if key == self._active_tab:
                btn.configure(fg_color=t.bg_hover, hover_color=t.bg_hover, text_color=t.accent)
            else:
                btn.configure(fg_color="transparent", hover_color=t.bg_hover, text_color=t.text_secondary)

    # ------------------------------------------------------------------
    # Event Handlers
    # ------------------------------------------------------------------
    @staticmethod
    def _weight_text(eth_weight: int) -> str:
        return f"Traffic Split:   Ethernet {eth_weight}%   /   Wi-Fi {100 - eth_weight}%"

    def _on_theme_changed(self, display_name: str) -> None:
        key = THEME_NAME_TO_KEY.get(display_name, "obsidian_amber")
        self.theme = get_theme(key)
        self.controller.update_settings(theme=key)
        self._apply_theme_colors()

    def _on_relaunch_admin(self) -> None:
        if relaunch_as_admin():
            self._on_close()
        else:
            messagebox.showwarning("Elevation Cancelled", "Administrator permission was not granted.")

    def _on_refresh_clicked(self) -> None:
        def _work() -> None:
            try:
                self.controller.refresh_adapters()
                self.controller.monitor.check_once()
                self.controller.log("Refreshed network adapters.")
            except Exception as exc:
                self.controller.log(f"Refresh error: {exc}")
            self._mark_dirty()

        threading.Thread(target=_work, daemon=True).start()

    def _on_adapter_selected(self, _key: str) -> None:
        eth_name = self.eth_card["var"].get()
        wifi_name = self.wifi_card["var"].get()
        self.controller.set_selected_adapters(
            "" if eth_name == "(None)" else eth_name,
            "" if wifi_name == "(None)" else wifi_name,
        )

    def _on_strategy_changed(self, value: str) -> None:
        strategy = "metric" if value == "Fast Metric" else "strict"
        self.strategy_help_lbl.configure(text=STRATEGY_HELP_TEXT.get(strategy, ""))
        self.controller.update_settings(switch_strategy=strategy)
        self.controller.log(f"Switch method set to: {value}")

    def _on_failover_toggled(self) -> None:
        enabled = bool(self.failover_var.get())
        self.controller.update_settings(auto_failover=enabled)
        self.controller.log(f"Auto-failover {'enabled' if enabled else 'disabled'}.")

    def _on_sys_proxy_toggled(self) -> None:
        self.controller.update_settings(apply_system_proxy=bool(self.sys_proxy_var.get()))

    def _on_policy_changed(self, display_val: str) -> None:
        policy = POLICY_DISPLAY_TO_KEY.get(display_val, "sticky_host")
        self.policy_help_lbl.configure(text=POLICY_HELP_TEXT.get(policy, ""))
        self.controller.update_settings(balance_policy=policy)
        self.controller.log(f"Balancing policy set to: {display_val}")

    def _on_weight_changed(self, raw_val: float) -> None:
        w = int(round(raw_val))
        self.weight_lbl.configure(text=self._weight_text(w))
        self.split_bar.set_data(w, self.theme)
        self.controller.update_settings(ethernet_weight=w)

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
        self.log_box.configure(state="disabled")

    def _switch_mode_async(self, mode: str) -> None:
        if self._busy:
            return
        if not self.controller.has_privileges():
            messagebox.showwarning(
                "Administrator Required",
                "Changing Windows routing metrics or adapter states requires Administrator privileges.\n\n"
                "Click 'Relaunch as Admin' in the top right.",
            )
            return

        self._busy = True
        self._set_mode_buttons_enabled(False)

        def _work() -> None:
            try:
                self.controller.set_mode(mode)
            except Exception as exc:
                self.controller.log(f"Error switching to {mode}: {exc}")
            finally:
                self._busy = False
                self._mark_dirty()

        threading.Thread(target=_work, daemon=True).start()

    def _set_mode_buttons_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for btn in (*self.mode_buttons.values(), self.reset_btn):
            btn.configure(state=state)

    # ------------------------------------------------------------------
    # Periodic UI Refresh & Animation
    # ------------------------------------------------------------------
    def _poll_updates(self) -> None:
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
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self._anim_phase = (self._anim_phase + 0.035) % 1.0
        self._dirty_state.clear()
        self._render_state()
        self.after(200, self._poll_updates)

    def _render_state(self) -> None:
        t = self.theme
        if not self._busy:
            self._set_mode_buttons_enabled(True)

        adapters: List[AdapterInfo] = list(self.controller.adapters)
        names = [a.name for a in adapters] or ["(None)"]

        health = self.controller.get_health_snapshot()
        stats = self.controller.get_proxy_stats()
        telem = self.controller.get_telemetry_snapshot()

        eth_up = False
        wifi_up = False

        for key, card in (("ethernet", self.eth_card), ("wifi", self.wifi_card)):
            dropdown: ctk.CTkOptionMenu = card["dropdown"]  # type: ignore[assignment]
            var: tk.StringVar = card["var"]  # type: ignore[assignment]
            dropdown.configure(values=names)

            selected = (
                self.controller.config.ethernet_adapter
                if key == "ethernet"
                else self.controller.config.wifi_adapter
            )
            var.set(selected if selected in names else "(None)")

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
                pill.configure(text="NONE", fg_color=t.border, text_color=t.text_muted)
                meta_left.configure(text="IP: —\nGateway: —")
                meta_right.configure(text="Metric: —\nLink: —")
            else:
                if adapter.status.lower() == "disabled":
                    pill.configure(text="DISABLED", fg_color=t.border_strong, text_color=t.text_muted)
                elif h and h.last_checked > 0:
                    if h.online:
                        is_online = True
                        lat = f"{h.latency_ms:.0f} ms" if h.latency_ms is not None else "OK"
                        jit = f" ±{h.jitter_ms:.0f}" if (h.jitter_ms is not None and h.jitter_ms > 0) else ""
                        loss_str = f" • {h.loss_pct:.0f}% loss" if h.loss_pct > 0 else ""
                        pill.configure(text=f"ONLINE • {lat}{jit}{loss_str}", fg_color=t.ok_color, text_color="#05140A")
                    else:
                        pill.configure(text="OFFLINE", fg_color=t.err_color, text_color="#FFFFFF")
                elif adapter.is_up:
                    is_online = True
                    pill.configure(text="LINK UP", fg_color=t.eth_color if key == "ethernet" else t.wifi_color, text_color="#051018")
                else:
                    pill.configure(text=adapter.status.upper(), fg_color=t.err_color, text_color="#FFFFFF")

                if adapter.metric is None:
                    priority_txt = "—"
                elif adapter.auto_metric:
                    priority_txt = f"Auto ({adapter.metric})"
                elif adapter.metric <= 10:
                    priority_txt = f"Primary ({adapter.metric})"
                elif adapter.metric >= 100:
                    priority_txt = f"Standby ({adapter.metric})"
                else:
                    priority_txt = f"Balanced ({adapter.metric})"
                meta_left.configure(text=f"IP: {adapter.ipv4 or '—'}\nRouter: {adapter.gateway or '—'}")
                meta_right.configure(text=f"Priority: {priority_txt}\nMax Link: {adapter.link_speed or '—'}")

            if key == "ethernet":
                eth_up = is_online
            else:
                wifi_up = is_online

            if tm is not None:
                down_lbl.configure(text=f"↓ {format_mbps(tm.down_mbps)}")
                up_peak_lbl.configure(text=f"↑ {format_mbps(tm.up_mbps)}\nPeak {format_mbps(tm.peak_down_mbps)}")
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

        # Sidebar Mode Buttons
        mode = self.controller.current_mode
        mode_accents = {
            MODE_GAMING: t.ok_color,
            MODE_ETHERNET: t.eth_color,
            MODE_WIFI: t.wifi_color,
            MODE_COMBINED: t.combined_color,
        }
        for m_key, btn in self.mode_buttons.items():
            if mode == m_key:
                acc = mode_accents[m_key]
                btn.configure(
                    fg_color=acc,
                    hover_color=acc,
                    border_color=acc,
                    text_color="#080B10" if t.appearance == "dark" else "#FFFFFF",
                )
            else:
                btn.configure(
                    fg_color=t.bg_card,
                    hover_color=t.bg_hover,
                    border_color=t.border,
                    text_color=t.text_primary,
                )

        # Contextual Mode Hint
        active_g = (self.controller.gaming_active_link or "best link").upper()
        hints = {
            MODE_GAMING: f"Active Mode: Gaming Stability — auto-locked onto {active_g} (lowest lag & packet loss, direct route, warm backup ready).",
            MODE_ETHERNET: "Active Mode: Ethernet Only — all traffic goes straight over your cable at full speed with zero slowdown.",
            MODE_WIFI: "Active Mode: Wi-Fi / LTE Only — all traffic goes straight over your wireless or hotspot connection.",
            MODE_COMBINED: "Active Mode: Combined Links — shares separate sites and apps across both connections (see Proxy tab to tune).",
            MODE_DEFAULT: "Active Mode: Windows Default — Windows is automatically picking which connection to use.",
        }
        self.mode_hint_lbl.configure(text=hints.get(mode, ""))

        # Proxy Tab Endpoints & Stats
        if self.controller.proxy.is_running:
            self.proxy_status_pill.configure(text="RUNNING", fg_color=t.ok_color, text_color="#05140A")
        else:
            self.proxy_status_pill.configure(text="STOPPED", fg_color=t.border_strong, text_color=t.text_muted)

        for row in self.endpoint_rows:
            row["addr_lbl"].configure(text=self._get_endpoint_address(str(row["key"])))

        e_st = stats.get("ethernet")
        w_st = stats.get("wifi")
        if e_st and w_st:
            self.proxy_stats_lbl.configure(
                text=(
                    f"Proxy Traffic Counters:\n"
                    f"Ethernet: {e_st.active_connections:>2} active • {e_st.total_connections:>4} total • "
                    f"↑ {format_bytes(e_st.bytes_sent)} / ↓ {format_bytes(e_st.bytes_recv)}\n"
                    f"Wi-Fi:    {w_st.active_connections:>2} active • {w_st.total_connections:>4} total • "
                    f"↑ {format_bytes(w_st.bytes_sent)} / ↓ {format_bytes(w_st.bytes_recv)}"
                )
            )

    def _on_close(self) -> None:
        self.controller.shutdown()
        self.destroy()
