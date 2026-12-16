"""Core orchestration controller for NetSwitcher."""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from .adapters import AdapterInfo, NetworkBackend, WindowsNetworkBackend, is_admin
from .app_control import (
    AppControlBackend,
    AppControlManager,
    AppNetworkUsage,
    MockAppControlBackend,
    WindowsAppControlBackend,
    normalize_app_key,
)
from .config import AppConfig, PROFILES, LINKS, parse_rules
from .state import Recovery, History, capture
from .traffic import adaptive_split
from .monitor import HealthMonitor, LinkHealth, probe_tcp_from_ip
from .proxy import LinkEndpoint, LinkStats, MultiLinkProxyServer
from .telemetry import LinkTelemetry, ThroughputMonitor


MODE_ETHERNET = "ethernet"
MODE_WIFI = "wifi"
MODE_COMBINED = "combined"
MODE_GAMING = "gaming"
MODE_DEFAULT = "default"

PRIMARY_METRIC = 5
SECONDARY_METRIC = 500
COMBINED_METRIC = 15


class NetSwitcherController:
    """Coordinates Windows adapter switching, auto-failover, and the multi-link proxy."""

    def __init__(
        self,
        backend: Optional[NetworkBackend] = None,
        config: Optional[AppConfig] = None,
        demo_mode: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
        on_state_change: Optional[Callable[[], None]] = None,
        probe_fn: Optional[Callable[[str], Tuple[bool, Optional[float], str]]] = None,
        app_backend: Optional[AppControlBackend] = None,
    ) -> None:
        self.backend: NetworkBackend = backend or WindowsNetworkBackend()
        self.config: AppConfig = config or AppConfig.load()
        self.demo_mode = demo_mode
        self._on_log = on_log
        self._on_state_change = on_state_change
        effective_app_backend = app_backend or (MockAppControlBackend() if demo_mode else WindowsAppControlBackend())
        self.app_control = AppControlManager(effective_app_backend, demo_mode=demo_mode)

        self.config.validate()
        self.recovery = Recovery(self.backend, self.demo_mode)
        self.history = History(self.demo_mode)
        self._lock = threading.RLock()
        self._stopping = False
        self._ready = False
        self._session = False
        self._previous_health = {}
        self._preferred = None
        self._last_quota = None
        self._last_quality = 0.0
        self._last_retry = 0.0
        self._quota_warning = False
        self.adaptive_weight = self.config.ethernet_weight
        self.reason = ""
        self._better_samples = 0
        self._quota_blocked = False
        self._last_notice = ""
        self._log_lock = threading.Lock()
        self.adapters: List[AdapterInfo] = []
        self.current_mode: str = MODE_DEFAULT
        self.gaming_active_link: Optional[str] = None  # "ethernet" | "wifi" while in MODE_GAMING
        self.logs: List[str] = []
        self._last_failover_ts: float = 0.0
        self._last_adapter_scan_ts: float = 0.0

        self.proxy = MultiLinkProxyServer(
            http_port=self.config.http_proxy_port,
            socks_port=self.config.socks_proxy_port,
            ethernet_pin_port=self.config.ethernet_pin_port,
            wifi_pin_port=self.config.wifi_pin_port,
            policy=self.config.balance_policy,
            ethernet_weight=self.config.ethernet_weight,
            log_callback=self.log,
        )

        effective_probe = probe_fn
        if effective_probe is None:
            if demo_mode:
                effective_probe = self._demo_probe
            else:
                effective_probe = probe_tcp_from_ip

        self.monitor = HealthMonitor(
            get_endpoints=self._get_monitor_endpoints,
            on_update=self._handle_health_update,
            interval_sec=self.config.health_interval_sec,
            probe_fn=effective_probe,
        )

        self.telemetry = ThroughputMonitor(
            get_if_indices=self._get_adapter_indices,
            interval_sec=1.0,
            demo_mode=demo_mode,
        )

        self.telemetry.on_bytes = self._count_bytes
        self.monitor.on_error = lambda msg: self.log(f"Monitor error: {msg}")
        self._apply_controls()

    @staticmethod
    def _demo_probe(source_ip: str) -> Tuple[bool, Optional[float], str]:
        if not source_ip:
            return False, None, "No IP"
        return True, 18.5, ""

    def log(self, message: str) -> None:
        self.history.event(message)
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {message}"
        with self._log_lock:
            self.logs.append(line)
            if len(self.logs) > 250:
                self.logs = self.logs[-250:]
        if self._on_log:
            try:
                self._on_log(line)
            except Exception:
                pass

    def _notify(self) -> None:
        if self._on_state_change:
            try:
                self._on_state_change()
            except Exception:
                pass

    def has_privileges(self) -> bool:
        return True if self.demo_mode else is_admin()

    def refresh_adapters(self) -> List[AdapterInfo]:
        with self._lock:
            adapters = self.backend.list_adapters()
            self.adapters = adapters
            self._auto_select_adapters_if_needed()
            self._sync_proxy_links()
        self._notify()
        return adapters

    def _auto_select_adapters_if_needed(self) -> None:
        if not self.config.ethernet_adapter:
            eth = next((a for a in self.adapters if a.kind == "ethernet"), None)
            self.config.ethernet_adapter = eth.name if eth else ""

        if not self.config.wifi_adapter or self.config.wifi_adapter == self.config.ethernet_adapter:
            wifi = next(
                (a for a in self.adapters if a.kind == "wifi" and a.name != self.config.ethernet_adapter),
                None,
            )
            self.config.wifi_adapter = wifi.name if wifi else ""

    def get_adapter(self, key: str) -> Optional[AdapterInfo]:
        target_name = self.config.ethernet_adapter if key == "ethernet" else self.config.wifi_adapter
        if not target_name:
            return None
        for adapter in self.adapters:
            if adapter.name == target_name:
                return adapter
        return None


    def set_selected_adapters(self, ethernet_name: str, wifi_name: str) -> None:
        with self._lock:
            if self.current_mode != MODE_DEFAULT:
                raise ValueError("Restore your current session before changing adapters.")
            if ethernet_name and ethernet_name == wifi_name:
                raise ValueError("Choose two different adapters.")
            if {ethernet_name, wifi_name} - {"", *(a.name for a in self.adapters)}:
                raise ValueError("That adapter has disconnected. Refresh the list.")
            self.update_settings(ethernet_adapter=ethernet_name, wifi_adapter=wifi_name)
            self._sync_proxy_links()
            self.log(f"Adapter selection saved. Cable {ethernet_name or 'none'}, wireless {wifi_name or 'none'}.")

    def update_settings(self, **changes):
        with self._lock:
            cfg = self.config
            if "ethernet_weight" in changes:
                changes["ethernet_weight"] = max(0, min(100, int(changes["ethernet_weight"])))
            previous = replace(cfg)
            updated = replace(cfg, **changes)
            updated.validate()
            if updated.switch_strategy == "strict" and changes.get("auto_failover"):
                raise ValueError("Use Fast Metric to keep the backup ready.")
            if cfg.switch_strategy != updated.switch_strategy and self.current_mode in LINKS:
                raise ValueError("Restore the current session before changing the switch method.")
            if updated.ethernet_adapter and updated.ethernet_adapter == updated.wifi_adapter:
                raise ValueError("Choose different adapters.")
            old_proxy = cfg.apply_system_proxy
            change_proxy = old_proxy != updated.apply_system_proxy and self.current_mode == MODE_COMBINED
            try:
                for k in updated.__dataclass_fields__:
                    setattr(cfg, k, getattr(updated, k))
                cfg.save()
                if change_proxy:
                    if cfg.apply_system_proxy:
                        self._enable_proxy()
                    else:
                        self._release_proxy()
                self.monitor.interval_sec = cfg.health_interval_sec
                self._apply_controls()
            except Exception:
                for k in previous.__dataclass_fields__:
                    setattr(cfg, k, getattr(previous, k))
                cfg.save()
                self._apply_controls()
                raise
        self._notify()

    def profile(self, name):
        if name not in PROFILES:
            raise ValueError("Unknown profile")
        profile = PROFILES[name].copy()
        saved = self.config.profiles.get(name)
        if isinstance(saved, dict):
            profile.update({k: v for k, v in saved.items() if k in profile and type(v) is type(profile[k])})
        if profile["mode"] not in (*LINKS, MODE_GAMING, MODE_COMBINED):
            raise ValueError("Invalid profile mode")
        return profile

    def save_profile(self, name, values):
        if name not in PROFILES or set(values) != set(PROFILES[name]):
            raise ValueError("Invalid profile")
        if values["mode"] not in (*LINKS, MODE_GAMING, MODE_COMBINED):
            raise ValueError("Invalid profile mode")
        replace(self.config, **{k: v for k, v in values.items() if k != "mode"}).validate()
        self.update_settings(profiles={**self.config.profiles, name: dict(values)})
        self.log(f"Saved {name} profile.")

    def apply_profile(self, name):
        with self._lock:
            settings = self.profile(name)
            mode = settings.pop("mode")
            before = replace(self.config)
            prefs = dict(settings, switch_strategy="metric", auto_failover=True)
            updated = replace(before, **prefs)
            updated.validate()
            try:
                for k, v in prefs.items():
                    setattr(self.config, k, v)
                self.config.save()
                self.set_mode(mode)
            except Exception:
                for k in prefs:
                    setattr(self.config, k, getattr(before, k))
                self.config.save()
                self._apply_controls()
                raise
            self.log(f"Applied {name} profile.")

    def _get_monitor_endpoints(self):
        return {key: a.ipv4 if (a := self.get_adapter(key)) and a.is_up else None for key in LINKS}

    def _get_adapter_indices(self):
        return {key: a.if_index if (a := self.get_adapter(key)) and a.is_up else None for key in LINKS}

    def _sync_proxy_links(self):
        health = self.monitor.get_snapshot()
        self.proxy.update_links({
            key: LinkEndpoint(key, a.name, a.ipv4, not h.last_checked or h.source != a.ipv4 or h.online)
            for key, h in health.items() if (a := self.get_adapter(key)) and a.is_up
        })

    def _count_bytes(self, key, rx, tx):
        self.history.add(key, rx, tx)
        if key == "wifi" and self.config.wifi_limit_gb and not self._quota_blocked:
            if self.history.usage(self.config.cycle_day)["wifi"] >= self.config.wifi_limit_gb * 1_000_000_000:
                # Enforce the proxy allowance on the one-second byte sample, even during a slow probe.
                self._apply_controls()

    def _apply_controls(self):
        cfg = self.config
        used = self.history.usage(cfg.cycle_day)["wifi"]
        self._quota_blocked = bool(cfg.wifi_limit_gb and used >= cfg.wifi_limit_gb * 1_000_000_000)
        self.proxy.set_controls(parse_rules(cfg.rules), {"wifi"} if self._quota_blocked else set(),
                                {"wifi": cfg.wifi_mbps, "ethernet": cfg.ethernet_mbps})
        self.proxy.update_policy(cfg.balance_policy, self.adaptive_weight if cfg.balance_policy == "adaptive" else cfg.ethernet_weight)

    def _quality(self, health, now):
        stats = self.proxy.get_stats()
        telem = self.telemetry.get_snapshot()
        for key, h in health.items():
            if self._previous_health.get(key) != h.online:
                self._previous_health[key] = h.online
                self.log(f"{key.upper()} is " + ("online." if h.online else f"unavailable. {h.error}"))
            self.proxy.set_link_health(key, h.online)
        if now - self._last_quality >= 60:
            self._last_quality = now
            lines = []
            for k, h in health.items():
                if h.online:
                    lines.append(f"{k} {h.latency_ms or 0:.0f} ms, jitter {h.jitter_ms or 0:.0f} ms, "
                                 f"{h.loss_pct:.0f}% failed checks, {telem[k].down_mbps:.1f} Mbps down")
            if lines:
                self.log("Quality | " + " | ".join(lines))
        if self.config.balance_policy == "adaptive":
            self.adaptive_weight = adaptive_split({k: self.get_adapter(k) for k in LINKS}, health, telem, stats, self.adaptive_weight)
        limit = self.config.wifi_limit_gb * 1_000_000_000
        used = self.history.usage(self.config.cycle_day)["wifi"]
        self._apply_controls()
        level = 2 if self._quota_blocked else (1 if limit and used >= limit * .8 else 0)
        if level != self._last_quota:
            self._last_quota = level
            if level:
                msg = ("Wi-Fi budget reached. Proxy Wi-Fi traffic paused. Windows apps can still use Wi-Fi."
                       if level == 2 else "Wi-Fi budget is at least 80% used.")
                self._last_notice = msg
                self.log(msg)
            if level == 0 and self._quota_warning:
                self.log("Wi-Fi budget is available again.")
            self._quota_warning = bool(level)

    def _handle_health_update(self, snapshot):
        if self._stopping or not self._lock.acquire(blocking=False):
            return
        try:
            if self._stopping:
                return
            now = time.monotonic()
            if not self.demo_mode and now - self._last_adapter_scan_ts >= 12:
                self._last_adapter_scan_ts = now
                self.refresh_adapters()
            if any((h.source or None) != self._get_monitor_endpoints()[k] for k, h in snapshot.items()):
                return
            self._quality(snapshot, now)
            if self.current_mode == MODE_DEFAULT or not self._session or now - self._last_retry < 5:
                return
            gaming = self.current_mode == MODE_GAMING
            if self.current_mode == MODE_COMBINED:
                if not self.proxy.is_running:
                    self.log("Proxy stopped unexpectedly. Restoring the previous settings.")
                    self._restore()
                    return
                cap = self._quota_blocked and snapshot["ethernet"].online
                if cap != getattr(self, "_limited_metrics", False):
                    self.set_mode(MODE_COMBINED, automatic=True)
                return
            active = self.gaming_active_link if gaming else self.current_mode
            backup = "wifi" if active == "ethernet" else "ethernet"
            cur, other = snapshot[active], snapshot[backup]
            clearly_better = cur.online and other.online and other.stability_score - cur.stability_score >= 22
            self._better_samples = self._better_samples + 1 if clearly_better else 0
            if not other.online or (backup == "wifi" and self._quota_blocked):
                return
            reason = ""
            elapsed = now - self._last_failover_ts
            if active == "wifi" and self._quota_blocked:
                reason = "wireless budget reached"
            elif not gaming and not self.config.auto_failover:
                return
            elif not cur.online:
                if cur.consecutive_failures >= (2 if gaming else self.config.failover_threshold):
                    reason = f"{active} failed {cur.consecutive_failures} checks"
            elif elapsed >= 10 and other.consecutive_successes >= 3:
                preferred = self.config.preference if gaming else self._preferred
                if (preferred == backup and now - other.healthy_since >= self.config.return_after_sec
                        and elapsed >= self.config.return_after_sec and other.loss_pct <= 5
                        and other.stability_score >= cur.stability_score - 8):
                    reason = f"preferred {backup} stable for {self.config.return_after_sec}s"
                elif gaming and elapsed >= 15 and self._better_samples >= 3:
                    reason = f"{backup} quality {other.stability_score:.0f} vs {cur.stability_score:.0f}"
            if reason:
                self.set_mode(MODE_GAMING if gaming else backup, automatic=True, target=backup)
                self.reason = f"Switched to {backup} because {reason}."
                self.log(self.reason)
        except Exception as exc:
            self._last_retry = time.monotonic()
            self.log(f"Automatic update failed. {exc}")
        finally:
            self._lock.release()
            self._notify()

    def _verify(self, key):
        a = self.get_adapter(key)
        if not a:
            raise RuntimeError(f"Select a connected {key} adapter.")
        if key == "wifi" and self._quota_blocked:
            raise RuntimeError("Wi-Fi usage limit reached. Review the allowance in Profiles & usage.")
        if a.status.lower() == "disabled":
            self.backend.set_adapter_enabled(a.name, True)
            for _ in range(8):
                self.refresh_adapters()
                a = self.get_adapter(key)
                if a and a.is_up:
                    break
                if not self.demo_mode:
                    time.sleep(.35)
        if not a or not a.is_up:
            raise RuntimeError(f"{key} has no working IPv4 address.")
        ok, _, detail = self.monitor._probe_fn(a.ipv4)
        if not ok:
            raise RuntimeError(f"{key} failed the internet check. {detail}")
        return a

    def _apply_direct_link_priority(self, key, strict, verified=None):
        primary = verified or self._verify(key)
        secondary = self.get_adapter("wifi" if key == "ethernet" else "ethernet")
        self.backend.set_interface_metric(primary.if_index, PRIMARY_METRIC)
        if secondary is None:
            return
        if strict:
            if secondary.status.lower() != "disabled":
                self.backend.set_adapter_enabled(secondary.name, False)
        else:
            if secondary.status.lower() == "disabled":
                self.backend.set_adapter_enabled(secondary.name, True)
            self.backend.set_interface_metric(secondary.if_index, SECONDARY_METRIC)

    def _pick_most_stable_link(self, eth_h, wifi_h):
        scores = {}
        for k, h in zip(LINKS, (eth_h, wifi_h)):
            a = self.get_adapter(k)
            if not a or not a.is_up or (k == "wifi" and self._quota_blocked):
                continue
            tested = h and h.last_checked and h.source == a.ipv4
            if tested and not h.online:
                continue
            scores[k] = (h.stability_score if tested else 80) + (5 if self.config.preference == k else 0)
        return max(scores, key=scores.get) if scores else None

    def _enable_proxy(self):
        if not self.proxy.is_running:
            raise RuntimeError("Start the proxy before enabling Windows integration.")
        prior = self.backend.get_system_proxy()
        journal = self.recovery.data
        self.recovery.protect({}, prior)
        server = f"127.0.0.1:{self.proxy.bound_http_port}"
        try:
            self.backend.set_system_proxy(enabled=True, server=server)
            applied = self.backend.get_system_proxy()
            if not applied["enabled"] or applied["server"] != server:
                raise RuntimeError("Windows did not accept the local proxy.")
        except Exception:
            self.recovery.restore_proxy(prior)
            self.recovery.store(journal)
            raise
        self.log(f"Windows proxy enabled on {server}.")

    def _release_proxy(self):
        saved = self.recovery.data
        if "proxy" in saved:
            self.recovery.restore_proxy(saved["proxy"])
            self.recovery.store({k: v for k, v in saved.items() if k != "proxy"})
            self.log("Previous Windows proxy restored.")

    def _restore(self):
        if self.recovery.error:
            raise RuntimeError(self.recovery.error)
        self._release_proxy()
        if self.proxy.is_running:
            self.proxy.stop()
        self.reason = "Restoration pending. Check Diagnostics if an adapter has disconnected."
        self.current_mode = MODE_DEFAULT
        self.gaming_active_link = None
        self.recovery.restore_adapters(self.recovery.data.get("adapters", {}))
        self.recovery.store({})
        self._preferred = None
        self._session = False
        self.reason = "Monitoring only. No pending NetSwitcher changes."
        self.log(self.reason)
        self.refresh_adapters()

    def _guard(self):
        if self.demo_mode:
            return
        if not self.has_privileges():
            raise RuntimeError("Relaunch as Admin before changing Windows settings.")
        if self.recovery.error:
            raise RuntimeError(self.recovery.error)
        if not self.proxy.is_running:
            from .desktop import other_instance
            if other_instance():
                raise RuntimeError("Another NetSwitcher is running. Reset and exit that copy first.")

    def set_mode(self, mode, automatic=False, target=None):
        if mode not in (*LINKS, MODE_GAMING, MODE_DEFAULT, MODE_COMBINED):
            raise ValueError(f"Unsupported mode {mode}")
        with self._lock:
            if self._stopping:
                raise RuntimeError("NetSwitcher is closing.")
            self._guard()
            if mode == MODE_DEFAULT:
                if self.has_privileges():
                    try:
                        self.app_control.restore_all()
                    except Exception as exc:
                        self.log(f"Note: could not clear app pause rules: {exc}")
                self._restore()
                return
            if not self._session and self.recovery.data:
                self._restore()
            self.refresh_adapters()
            selected = [self.get_adapter(k) for k in LINKS]
            if not any(selected):
                raise ValueError("Select a network adapter.")
            if selected[0] and selected[1] and selected[0].if_index == selected[1].if_index:
                raise ValueError("Choose different adapters.")
            self._apply_controls()
            before = capture(selected)
            previous = self.recovery.data
            was_running = self.proxy.is_running
            old_proxy = self.backend.get_system_proxy() if (
                (mode == MODE_COMBINED and self.config.apply_system_proxy) or "proxy" in previous) else None
            self.recovery.protect(before)
            self._session = True
            try:
                if mode == MODE_COMBINED:
                    if not was_running:
                        self.proxy.start()
                    working = []
                    for key, adapter in zip(LINKS, selected):
                        if not adapter or (key == "wifi" and self._quota_blocked):
                            continue
                        try:
                            self._verify(key)
                            working.append(key)
                        except RuntimeError as exc:
                            self.log(str(exc))
                    if not working:
                        raise RuntimeError("No available connection passed the internet check.")
                    self._sync_proxy_links()
                    for key in LINKS:
                        self.proxy.set_link_health(key, key in working)
                    for key in LINKS:
                        a = self.get_adapter(key)
                        if a and a.status.lower() != "disabled":
                            metric = (PRIMARY_METRIC if key == "ethernet" else SECONDARY_METRIC) if self._quota_blocked else COMBINED_METRIC
                            self.backend.set_interface_metric(a.if_index, metric)
                    if self.config.apply_system_proxy:
                        self._enable_proxy()
                    else:
                        self._release_proxy()
                    self._limited_metrics = self._quota_blocked
                    note = "Combined proxy active on " + " and ".join(working) + "."
                else:
                    if mode == MODE_GAMING:
                        h = self.monitor.get_snapshot()
                        target = target or self._pick_most_stable_link(h["ethernet"], h["wifi"])
                        if not target:
                            raise RuntimeError("No healthy link for Gaming. Refresh and try again.")
                    else:
                        target = mode
                    strict = mode != MODE_GAMING and self.config.switch_strategy == "strict"
                    verified = None
                    if mode == MODE_GAMING and not automatic:
                        try:
                            verified = self._verify(target)
                        except RuntimeError as exc:
                            self.log(f"Initial gaming check failed. {exc}")
                            target = "wifi" if target == "ethernet" else "ethernet"
                    self._apply_direct_link_priority(target, strict, verified)
                    self._release_proxy()
                    note = ("Gaming prefers " if mode == MODE_GAMING else "Windows IPv4 priority set to ") + target + "."
                self.refresh_adapters()
                if mode == MODE_COMBINED:
                    for key in working:
                        a = self.get_adapter(key)
                        expected = PRIMARY_METRIC if self._quota_blocked else COMBINED_METRIC
                        if not a or not a.is_up or a.auto_metric or a.metric != expected:
                            raise RuntimeError(f"Could not verify {key} priority for Combined mode.")
                else:
                    a = self.get_adapter(target)
                    if not a or not a.is_up or a.auto_metric or a.metric != PRIMARY_METRIC:
                        raise RuntimeError("Could not verify the new link priority.")
                    secondary = self.get_adapter("wifi" if target == "ethernet" else "ethernet")
                    if secondary and strict and secondary.status.lower() != "disabled":
                        raise RuntimeError("Windows did not disable the standby adapter.")
                    if secondary and secondary.is_up and not strict and secondary.metric != SECONDARY_METRIC:
                        raise RuntimeError("Windows did not set standby priority.")
                    if was_running:
                        self.proxy.stop()
            except Exception as exc:
                try:
                    if old_proxy is not None:
                        self.recovery.restore_proxy(old_proxy)
                    if not was_running and self.proxy.is_running:
                        self.proxy.stop()
                    self.recovery.restore_adapters(before)
                    self.recovery.store(previous)
                    self._session = bool(previous)
                    self.refresh_adapters()
                except Exception as restore_exc:
                    self._session = False
                    raise RuntimeError(f"{exc} Recovery pending. Use Emergency restore. {restore_exc}") from exc
                self.log(f"Switch cancelled. Previous settings retained. {exc}")
                raise
            self._better_samples = 0
            self.current_mode = mode
            self.gaming_active_link = target if mode == MODE_GAMING else None
            self._last_failover_ts = time.monotonic()
            if not automatic:
                self._preferred = mode if mode in LINKS else None
            self.reason = note
            self.log(note)
            self._notify()

    def get_proxy_stats(self):
        return self.proxy.get_stats()

    def get_health_snapshot(self):
        return self.monitor.get_snapshot()

    def get_telemetry_snapshot(self):
        return self.telemetry.get_snapshot()

    # ------------------------------------------------------------------
    # App Data Manager & Focus Whitelist Control
    # ------------------------------------------------------------------
    def refresh_apps(self) -> List[AppNetworkUsage]:
        apps = self.app_control.refresh(list(self.config.app_whitelist))
        self._notify()
        return apps

    def get_apps_snapshot(self) -> List[AppNetworkUsage]:
        return self.app_control.get_snapshot()

    def toggle_app_whitelist(self, exe_path: str, whitelisted: bool) -> List[AppNetworkUsage]:
        with self._lock:
            target_key = normalize_app_key(exe_path)
            current = [p for p in self.config.app_whitelist if normalize_app_key(p) != target_key]
            if whitelisted:
                current.append(exe_path.strip())
            self.update_settings(app_whitelist=current)
            if whitelisted and self.app_control.focus_mode:
                self.app_control.resume_app(exe_path)
            self.log(
                f"{'Added to' if whitelisted else 'Removed from'} Focus Whitelist: {exe_path}"
            )
            return self.refresh_apps()

    def set_app_paused(self, exe_path: str, paused: bool) -> List[AppNetworkUsage]:
        self._guard()
        with self._lock:
            if paused:
                self.app_control.pause_app(exe_path)
                self.log(f"Paused internet access for {exe_path}.")
            else:
                self.app_control.resume_app(exe_path)
                self.log(f"Resumed internet access for {exe_path}.")
            return self.refresh_apps()

    def set_focus_mode(self, enabled: bool) -> List[AppNetworkUsage]:
        self._guard()
        with self._lock:
            paused_n, resumed_n = self.app_control.set_focus_mode(enabled, list(self.config.app_whitelist))
            if enabled:
                self.log(
                    f"Focus Mode ON: paused {paused_n} non-whitelisted app(s)"
                    + (f" and resumed {resumed_n} whitelisted app(s)." if resumed_n else ".")
                )
            else:
                self.log(f"Focus Mode OFF: restored internet access for {resumed_n} paused app(s).")
            return self.refresh_apps()

    def restore_all_apps(self) -> List[AppNetworkUsage]:
        if not self.has_privileges():
            return self.app_control.get_snapshot()
        with self._lock:
            restored = self.app_control.restore_all()
            if restored:
                self.log(f"Restored internet access for {restored} paused app(s).")
            else:
                self.log("All apps already have normal internet access.")
            return self.refresh_apps()

    def start_background_services(self):
        with self._lock:
            if self._stopping or self._ready:
                return
            if self.recovery.data or self.recovery.error:
                try:
                    self._guard()
                    self._restore()
                except Exception as exc:
                    self.reason = f"Recovery pending. {exc}"
                    self.log(self.reason)
            self.refresh_adapters()
            self._last_adapter_scan_ts = time.monotonic()
            self.monitor.start()
            self.telemetry.start()
            self._ready = True

    def shutdown(self):
        self._stopping = True
        self.telemetry.stop()
        self.monitor.stop()
        try:
            with self._lock:
                if self.has_privileges() and self.app_control.has_session_blocks():
                    try:
                        self.app_control.restore_all()
                    except Exception:
                        pass
                if self._session or self.proxy.is_running:
                    self._restore()
        except Exception:
            self._stopping = False
            if self._ready:
                self.telemetry.start()
                self.monitor.start()
            raise
        finally:
            self.history.flush()
