"""CustomTkinter controls shared by the settings, usage and diagnostics views."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .config import PROFILES
from .desktop import set_startup, startup_enabled, tray_icon, other_instance
from .diagnostics import diagnose
from .state import billing_period

MODES = {"Gaming Stability": "gaming", "Prefer Ethernet": "ethernet", "Prefer Wi-Fi": "wifi", "Combined Links": "combined"}
PREFS = {"Ethernet": "ethernet", "Wi-Fi": "wifi", "Best quality": "best"}
BALANCING = {"Adaptive": "adaptive", "Sticky by host": "sticky_host", "Weighted": "weighted", "Round-robin": "round_robin"}


def display(mapping, value):
    return next(k for k, v in mapping.items() if v == value)


class Panels:
    def _make_page(self, key):
        frame = ctk.CTkFrame(self.content_stack, fg_color="transparent")
        frame.grid(row=0, column=0, sticky="nsew")
        self.tab_frames[key] = frame
        scroll = ctk.CTkScrollableFrame(frame, fg_color="transparent", corner_radius=0)
        scroll.pack(expand=True, fill="both")
        self._styled.append((scroll, "scroll"))
        return scroll

    def _section(self, page, title, note=""):
        card = ctk.CTkFrame(page, corner_radius=11, border_width=1)
        card.pack(fill="x", pady=(0, 13), padx=(0, 6))
        self._styled.append((card, "card"))
        inside = ctk.CTkFrame(card, fg_color="transparent")
        inside.pack(fill="x", padx=18, pady=15)
        self._text(inside, title, "heading")
        if note:
            self._text(inside, note)
        return inside

    def _text(self, parent, text, style="body"):
        bold = style in ("heading", "number")
        label = ctk.CTkLabel(parent, text=text, anchor="w", justify="left", height=20, wraplength=598,
                            font=ctk.CTkFont("Segoe UI", size=16 if bold else 12, weight="bold" if bold else "normal"))
        label.pack(fill="x", pady=(0, 4))
        self._styled.append((label, style))
        return label

    def _line(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(5, 5))
        return row

    def _field(self, row, caption, value, choices=None, width=154, command=None):
        box = ctk.CTkFrame(row, fg_color="transparent")
        box.pack(side="left", padx=(0, 12))
        self._text(box, caption)
        variable = tk.StringVar(value=str(value))
        if choices:
            field = ctk.CTkOptionMenu(box, variable=variable, values=list(choices), width=width, height=31,
                                      dynamic_resizing=False, command=command, font=ctk.CTkFont("Segoe UI", 12))
            self._styled.append((field, "menu"))
        else:
            field = ctk.CTkEntry(box, textvariable=variable, width=width, height=31, font=ctk.CTkFont("Segoe UI", 13))
            self._styled.append((field, "entry"))
        field.pack(anchor="w")
        return variable

    def _button(self, row, title, callback, primary=False, width=132):
        button = ctk.CTkButton(row, text=title, command=callback, height=32, width=width,
                               corner_radius=7, border_width=1, font=ctk.CTkFont("Segoe UI", 12, weight="bold"))
        button.pack(side="left", padx=(0, 9))
        self._styled.append((button, "action" if primary else "secondary"))
        return button

    def _switch(self, box, title, value, callback=None):
        variable = tk.BooleanVar(value=value)
        switch = ctk.CTkSwitch(box, text=title, variable=variable, command=callback, font=ctk.CTkFont("Segoe UI", 12))
        switch.pack(anchor="w", pady=5)
        self._styled.append((switch, "switch"))
        return variable

    def _paint_panels(self):
        t = self.theme
        colors = {
            "heading": dict(text_color=t.text_primary),
            "body": dict(text_color=t.text_secondary),
            "number": dict(text_color=t.accent),
            "card": dict(fg_color=t.bg_card, border_color=t.border),
            "scroll": dict(fg_color=t.bg_app, scrollbar_button_color=t.border_strong, scrollbar_button_hover_color=t.accent),
            "entry": dict(fg_color=t.bg_well, border_color=t.border_strong, text_color=t.text_primary),
            "menu": dict(fg_color=t.bg_well, button_color=t.bg_hover, button_hover_color=t.border_strong, text_color=t.text_primary),
            "action": dict(fg_color=t.accent, text_color=t.accent_fg, border_color=t.accent, hover_color=t.accent_hover),
            "secondary": dict(fg_color=t.bg_well, text_color=t.text_primary, border_color=t.border_strong, hover_color=t.bg_hover),
            "switch": dict(text_color=t.text_primary, progress_color=t.accent),
            "bar": dict(fg_color=t.bg_hover, progress_color=t.wifi_color),
        }
        for widget, role in self._styled:
            widget.configure(**colors[role])

    def _build_panels(self):
        cfg = self.controller.config
        self._styled = []
        page = self._make_page("profiles")
        profile = self._section(page, "Connection profiles",
            "Choose a preset, adjust its settings, then save or apply. Applying a profile uses Fast Metric and automatic backup.")
        row = self._line(profile)
        self.profile_name = self._field(row, "Saved profile", "Everyday", PROFILES, 168, self._load_profile)
        self.profile_mode = self._field(row, "Mode", "", MODES, 172)
        self.profile_preference = self._field(row, "Gaming preference", "", PREFS, 164)
        row = self._line(profile)
        self.profile_policy = self._field(row, "Combined policy", "", BALANCING, 168)
        self.profile_split = self._field(row, "Ethernet weight, %", 50, width=172)
        self.profile_proxy = self._switch(profile, "Use the Windows browser proxy in Combined mode", False)
        self._load_profile()
        row = self._line(profile)
        self._button(row, "Save and apply", lambda: self._save_profile(True), True)
        self._button(row, "Save preset", lambda: self._save_profile(False))
        self._button(row, "Load original", lambda: self._load_profile(original=True))
        self.profile_note = self._text(profile, "Adaptive uses measured quality instead of a fixed split.")

        fail = self._section(page, "Gaming and automatic return",
            "Gaming prefers the selected link when quality is close. Direct modes return to your chosen primary once it stays healthy.")
        row = self._line(fail)
        self.preference = self._field(row, "Gaming preference", display(PREFS, cfg.preference), PREFS, 148)
        self.stable_sec = self._field(row, "Return after, s", cfg.return_after_sec, width=126)
        self.failure_count = self._field(row, "Direct failures", cfg.failover_threshold, width=115)
        self.interval = self._field(row, "Check every, s", cfg.health_interval_sec, width=126)
        row = self._line(fail)
        self._button(row, "Save monitoring", self._save_monitor, True, 146)
        self.monitor_note = self._text(fail, "Gaming responds to two consecutive failures. Quality changes require sustained evidence.")

        desktop = self._section(page, "Windows integration", "Sign-in starts monitoring in the tray. Switching requires administrator approval.")
        self.autostart = self._switch(desktop, "Start NetSwitcher when I sign in", not self.controller.demo_mode and startup_enabled(), self._startup_changed)
        self.min_tray = self._switch(desktop, "Hide in the tray when minimized", cfg.minimize_to_tray, self._minimize_changed)
        self._button(self._line(desktop), "Hide in tray", self._hide_to_tray)
        self.desktop_note = self._text(desktop, "Closing the window restores this session's settings and exits.")

        traffic = self._make_page("traffic")
        budget = self._section(traffic, "Wi-Fi data allowance",
            "Counts uploads and downloads while NetSwitcher monitors the selected adapters. Usage outside this time is not included.")
        self.usage_title = self._text(budget, "Reading counters…", "number")
        self.usage_bar = ctk.CTkProgressBar(budget, height=8)
        self.usage_bar.pack(fill="x", pady=(4, 9))
        self.usage_bar.set(0)
        self._styled.append((self.usage_bar, "bar"))
        self.usage_info = self._text(budget, "")
        row = self._line(budget)
        self.budget = self._field(row, "Monthly GB, 0 for unlimited", f"{cfg.wifi_limit_gb:g}", width=205)
        self.cycle_day = self._field(row, "Billing day, 1 to 28", cfg.cycle_day, width=164)
        row = self._line(budget)
        self._button(row, "Save allowance", self._save_budget, True)
        self._button(row, "Reset Wi-Fi usage", self._reset_usage, width=152)
        self.budget_note = self._text(budget, "At 80% you get a warning. At 100% Wi-Fi proxy streams stop and Ethernet is preferred when available. Direct apps can still use data.")

        rates = self._section(traffic, "Combined proxy speed limits",
            "Each limit covers all proxy streams on that connection, both directions together. Enter zero to remove a limit.")
        row = self._line(rates)
        self.cable_rate = self._field(row, "Ethernet Mbps", f"{cfg.ethernet_mbps:g}")
        self.wireless_rate = self._field(row, "Wi-Fi Mbps", f"{cfg.wifi_mbps:g}")
        self._button(self._line(rates), "Save speed limits", self._save_rates, True, 154)
        self.rate_note = self._text(rates, "Traffic sent directly through Windows is unaffected.")

        rules = self._section(traffic, "App and website rules",
            "Use the shared HTTP or SOCKS proxy. Dedicated ports take priority, then website rules, then detected app names. An unavailable pinned link refuses new connections.")
        row = self._line(rules)
        self.rule_target = self._field(row, "Route to", "Ethernet", ["Ethernet", "Wi-Fi", "Automatic"], 144)
        self.rule_domain = self._field(row, "Website or domain", "", width=230)
        row = self._line(rules)
        self._button(row, "Choose an app", self._pick_app)
        self._button(row, "Add website", self._add_host)
        self.rule_text = ctk.CTkTextbox(rules, font=ctk.CTkFont("Consolas", 13), height=110, border_width=1)
        self.rule_text.pack(fill="x", pady=8)
        self.rule_text.insert("1.0", cfg.rules)
        self._styled.append((self.rule_text, "entry"))
        self._button(self._line(rules), "Save rules", self._save_rules, True)
        self.rule_note = self._text(rules, "One per line. For example, app:browser.exe = wifi or host:example.com = ethernet. Delete a line to remove it. Unidentified apps use the shared policy.")

        diagnostics = self._make_page("diagnostics")
        checks = self._section(diagnostics, "Connection checks",
            "Test each router and internet path, Windows DNS and the local proxy. DNS uses your system resolver. Probes measure TCP connections.")
        self.check_button = self._button(self._line(checks), "Run checks", self._diagnose, True)
        self.check_result = self._text(checks, "Run checks to see the results here.")
        self.check_result.configure(font=ctk.CTkFont("Consolas", 12))
        quality = self._section(diagnostics, "Live link quality",
            "Latency is TCP connection time. Jitter is the average difference between successive timings. Failed checks are calculated over up to ten samples.")
        self.quality_text = self._text(quality, "Waiting for samples…")
        self.quality_text.configure(font=ctk.CTkFont("Consolas", 12))
        recovery = self._section(diagnostics, "Emergency restore",
            "Restore the original adapter state, IPv4 priorities and proxy saved by this version. Recovery is retried after an interrupted session.")
        self.restore_status = self._text(recovery, "Checking recovery status…")
        self._button(self._line(recovery), "Restore network settings", lambda: self._switch_mode_async("default"), True, 203)

    def _load_profile(self, name=None, original=False):
        name = name or self.profile_name.get()
        data = PROFILES[name] if original else self.controller.profile(name)
        self.profile_mode.set(display(MODES, data["mode"]))
        self.profile_preference.set(display(PREFS, data["preference"]))
        self.profile_policy.set(display(BALANCING, data["balance_policy"]))
        self.profile_split.set(str(data["ethernet_weight"]))
        self.profile_proxy.set(data["apply_system_proxy"])

    def _save_profile(self, apply):
        if self._busy or (apply and not self._allow_switch()):
            return
        name = self.profile_name.get()
        try:
            values = dict(mode=MODES[self.profile_mode.get()], preference=PREFS[self.profile_preference.get()],
                          balance_policy=BALANCING[self.profile_policy.get()], ethernet_weight=int(self.profile_split.get()),
                          apply_system_proxy=self.profile_proxy.get())
            self.controller.save_profile(name, values)
        except Exception as exc:
            self._error(exc)
            return
        self.profile_note.configure(text=f"{name} saved.")
        if apply:
            self._job(lambda: self.controller.apply_profile(name), lambda _: self._profile_done(name))

    def _profile_done(self, name):
        self.profile_note.configure(text=f"{name} applied. {self.controller.reason}")
        self.preference.set(display(PREFS, self.controller.config.preference))
        self._sync_controls()

    def _save_monitor(self):
        try:
            self.controller.update_settings(preference=PREFS[self.preference.get()], return_after_sec=int(self.stable_sec.get()),
                failover_threshold=int(self.failure_count.get()), health_interval_sec=float(self.interval.get()))
            self.monitor_note.configure(text="Saved. Monitoring will use these settings from the next cycle.")
        except Exception as exc:
            self._error(exc)

    def _save_budget(self):
        try:
            self.controller.update_settings(wifi_limit_gb=float(self.budget.get()), cycle_day=int(self.cycle_day.get()))
            self.budget_note.configure(text="Allowance saved. Only the local proxy can block streams. Windows can still use Wi-Fi directly.")
        except Exception as exc:
            self._error(exc)

    def _reset_usage(self):
        if messagebox.askyesno("Reset usage?", "Clear Wi-Fi usage for this billing period and release the proxy allowance?"):
            self.controller.history.reset_wifi(self.controller.config.cycle_day)
            self.controller._apply_controls()

    def _save_rates(self):
        try:
            self.controller.update_settings(ethernet_mbps=float(self.cable_rate.get()), wifi_mbps=float(self.wireless_rate.get()))
            self.rate_note.configure(text="Speed limits saved and applied to the proxy.")
        except Exception as exc:
            self._error(exc)

    def _add_rule(self, key):
        route = {"Ethernet": "ethernet", "Wi-Fi": "wifi", "Automatic": "auto"}[self.rule_target.get()]
        prior = self.rule_text.get("1.0", "end").strip()
        self.rule_text.delete("1.0", "end")
        self.rule_text.insert("1.0", (prior + "\n" if prior else "") + f"{key} = {route}")
        self.rule_text.see("end")
        self.rule_note.configure(text="Save rules to apply your edits to new connections.")

    def _pick_app(self):
        path = filedialog.askopenfilename(filetypes=[("Windows application", "*.exe")])
        if path:
            self._add_rule("app:" + Path(path).name)

    def _add_host(self):
        host = self.rule_domain.get().strip()
        if host:
            self._add_rule("host:" + host)
            self.rule_domain.set("")

    def _save_rules(self):
        try:
            self.controller.update_settings(rules=self.rule_text.get("1.0", "end").strip())
            self.rule_note.configure(text="Rules saved. They apply to new shared proxy connections.")
        except Exception as exc:
            self._error(exc)

    def _diagnose(self):
        if self._busy:
            return
        self.check_result.configure(text="Checking connections…")
        self._job(lambda: diagnose(self.controller), lambda txt: self.check_result.configure(text=txt))

    def _render_panels(self):
        c = self.controller
        cfg = c.config
        if self._active_tab == "traffic":
            usage = c.history.usage(cfg.cycle_day)
            used = usage["wifi"] / 1e9
            limit = cfg.wifi_limit_gb
            total = f"of {limit:g} GB" if limit else "with no limit"
            self.usage_title.configure(text=f"Wi-Fi    {used:.3f} GB {total}")
            self.usage_bar.set(min(1, used / limit) if limit else 0)
            self.usage_bar.configure(progress_color=self.theme.err_color if c._quota_blocked else self.theme.wifi_color)
            self.usage_info.configure(text=f"Since {billing_period(cfg.cycle_day)}    •    Ethernet {usage['ethernet']/1e9:.3f} GB    •    " +
                ("Wi-Fi proxy paused" if c._quota_blocked else "Monitoring") + ("\n" + c.history.error if c.history.error else ""))
        if self._active_tab == "diagnostics":
            rows = ["LINK         LATENCY    JITTER    FAILED     QUALITY"]
            for key, h in c.get_health_snapshot().items():
                if h.online:
                    rows.append(f"{key.upper():<12} {h.latency_ms or 0:>5.0f} ms   {h.jitter_ms or 0:>4.0f} ms     {h.loss_pct:>3.0f}%      {h.stability_score:>3.0f}/100")
                else:
                    rows.append(f"{key.upper():<12} {h.error or 'Waiting for check'}")
            self.quality_text.configure(text="\n".join(rows))
            self.restore_status.configure(text=c.recovery.error or (
                "A restore record is available." if c.recovery.data else "No pending changes saved by this version."))

    def _startup_changed(self):
        try:
            if self.controller.demo_mode:
                raise ValueError("Startup is disabled in demo mode.")
            set_startup(self.autostart.get())
            self.desktop_note.configure(text="Sign-in preference saved.")
        except Exception as exc:
            self.autostart.set(False if self.controller.demo_mode else startup_enabled())
            self._error(exc)

    def _minimize_changed(self):
        try:
            self.controller.update_settings(minimize_to_tray=self.min_tray.get())
        except Exception as exc:
            self.min_tray.set(self.controller.config.minimize_to_tray)
            self._error(exc)

    def _hide_to_tray(self):
        try:
            if not self._tray:
                self._tray = tray_icon(self._actions.put)
            self.withdraw()
        except Exception as exc:
            self._show_window()
            self._error(exc)

    def _show_window(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def _unmap(self, event):
        if event.widget is self and self.min_tray.get() and self.state() == "iconic" and not self._closing:
            self.after_idle(self._hide_to_tray)

    def _drain_actions(self):
        while True:
            try:
                action = self._actions.get_nowait()
            except queue.Empty:
                break
            if callable(action):
                action()
            elif action == "quit":
                self._on_close()
            elif action == "show":
                self._show_window()
            elif not self._closing:
                self._switch_mode_async(action)
        notice = self.controller._last_notice
        if notice:
            self.controller._last_notice = ""
            if self._tray and self.state() == "withdrawn":
                try:
                    self._tray.notify(notice, "NetSwitcher")
                except Exception:
                    self.controller.log(notice)
            else:
                messagebox.showinfo("Wi-Fi allowance", notice)

    def _error(self, exc):
        self.controller.log(f"Action failed. {exc}")
        if self.state() == "withdrawn":
            self._show_window()
        messagebox.showwarning("NetSwitcher", str(exc), parent=self)

    def _allow_switch(self):
        if self._busy:
            return False
        if not self.controller.demo_mode and other_instance():
            self._error("The previous NetSwitcher is still running. Use Reset Windows Defaults there, close it and try again.")
            return False
        if not self.controller.has_privileges():
            self._show_window()
            if messagebox.askyesno("Administrator required", "Reopen NetSwitcher as administrator? Select the mode again after reopening."):
                self._on_relaunch_admin()
            return False
        return True

    def _job(self, work, done=None):
        if self._busy or self._closing:
            return
        self._busy = True
        self._set_mode_controls_enabled(False)
        def finish(result=None, error=None):
            self._busy = False
            if self._closing:
                self._finish_close()
                return
            self._set_mode_controls_enabled(True)
            self._sync_controls()
            if error:
                self.check_result.configure(text="Operation failed. See connection history.")
                self._error(error)
            elif done:
                done(result)
            self._mark_dirty()
        def worker():
            try:
                result = work()
            except Exception as exc:
                self._actions.put(lambda err=exc: finish(error=err))
            else:
                self._actions.put(lambda: finish(result))
        threading.Thread(target=worker, daemon=True).start()

    def _finish_close(self):
        def destroy():
            if self._tray:
                self._tray.stop()
            self.destroy()
        def failed(exc):
            self._closing = False
            self._busy = False
            self._set_mode_controls_enabled(True)
            self._show_window()
            self.view_title_lbl.configure(text="Recovery pending")
            if not self.controller.proxy.is_running and "proxy" not in self.controller.recovery.data:
                if messagebox.askyesno("Adapter recovery pending",
                        f"{exc}\n\nExit and keep the restore record for the next launch? Choose No to retry here.", parent=self):
                    self._closing = True
                    destroy()
                    return
            else:
                self._error(f"Restore is incomplete. Retry Emergency restore before closing.\n{exc}")
        def worker():
            try:
                self.controller.shutdown()
            except Exception as exc:
                self._actions.put(lambda err=exc: failed(err))
            else:
                self._actions.put(destroy)
        threading.Thread(target=worker, daemon=True).start()
