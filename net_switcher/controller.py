"""Core orchestration controller for NetSwitcher."""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from .adapters import AdapterInfo, NetworkBackend, WindowsNetworkBackend, is_admin
from .config import AppConfig, DEFAULT_CONFIG_PATH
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
    ) -> None:
        self.backend: NetworkBackend = backend or WindowsNetworkBackend()
        self.config: AppConfig = config or AppConfig.load()
        self.demo_mode = demo_mode
        self._on_log = on_log
        self._on_state_change = on_state_change

        self._lock = threading.RLock()
        self._log_lock = threading.Lock()
        self.adapters: List[AdapterInfo] = []
        self.current_mode: str = MODE_DEFAULT
        self.gaming_active_link: Optional[str] = None  # "ethernet" | "wifi" while in MODE_GAMING
        self.logs: List[str] = []
        self._saved_system_proxy: Optional[Dict[str, object]] = None
        self._we_modified_system_proxy: bool = False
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

    @staticmethod
    def _demo_probe(source_ip: str) -> Tuple[bool, Optional[float], str]:
        if not source_ip:
            return False, None, "No IP"
        return True, 18.5, ""

    def log(self, message: str) -> None:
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
        adapters = self.backend.list_adapters()
        with self._lock:
            self.adapters = adapters
            self._auto_select_adapters_if_needed()
            self._sync_proxy_links()
        self._notify()
        return adapters

    def _auto_select_adapters_if_needed(self) -> None:
        names = {a.name for a in self.adapters}
        if self.config.ethernet_adapter not in names:
            eth = next((a for a in self.adapters if a.kind == "ethernet"), None)
            if eth is None and self.adapters:
                eth = self.adapters[0]
            self.config.ethernet_adapter = eth.name if eth else ""

        if self.config.wifi_adapter not in names or self.config.wifi_adapter == self.config.ethernet_adapter:
            wifi = next(
                (a for a in self.adapters if a.kind == "wifi" and a.name != self.config.ethernet_adapter),
                None,
            )
            if wifi is None:
                wifi = next((a for a in self.adapters if a.name != self.config.ethernet_adapter), None)
            self.config.wifi_adapter = wifi.name if wifi else ""

    def get_adapter(self, key: str) -> Optional[AdapterInfo]:
        target_name = self.config.ethernet_adapter if key == "ethernet" else self.config.wifi_adapter
        if not target_name:
            return None
        with self._lock:
            for adapter in self.adapters:
                if adapter.name == target_name:
                    return adapter
        return None

    def set_selected_adapters(self, ethernet_name: str, wifi_name: str) -> None:
        with self._lock:
            self.config.ethernet_adapter = ethernet_name
            self.config.wifi_adapter = wifi_name
            self.config.save()
            self._sync_proxy_links()
        self.log(f"Selected adapters — Ethernet: '{ethernet_name}', Wi-Fi: '{wifi_name}'")
        self._notify()

    def update_settings(
        self,
        *,
        switch_strategy: Optional[str] = None,
        auto_failover: Optional[bool] = None,
        balance_policy: Optional[str] = None,
        ethernet_weight: Optional[int] = None,
        apply_system_proxy: Optional[bool] = None,
        theme: Optional[str] = None,
    ) -> None:
        with self._lock:
            if switch_strategy is not None:
                self.config.switch_strategy = switch_strategy
            if auto_failover is not None:
                self.config.auto_failover = auto_failover
            if balance_policy is not None:
                self.config.balance_policy = balance_policy
            if ethernet_weight is not None:
                self.config.ethernet_weight = max(0, min(100, int(ethernet_weight)))
            if apply_system_proxy is not None:
                self.config.apply_system_proxy = apply_system_proxy
            if theme is not None:
                self.config.theme = theme
            self.config.save()

            self.proxy.update_policy(self.config.balance_policy, self.config.ethernet_weight)

            if apply_system_proxy is not None and self.current_mode == MODE_COMBINED and self.proxy.is_running:
                if apply_system_proxy:
                    self._enable_system_proxy()
                else:
                    self._restore_system_proxy()
        self._notify()

    def _sync_proxy_links(self) -> None:
        endpoints: Dict[str, LinkEndpoint] = {}
        health = self.monitor.get_snapshot()
        for key in ("ethernet", "wifi"):
            adapter = self.get_adapter(key)
            if adapter and adapter.ipv4 and adapter.status.lower() == "up":
                h = health.get(key)
                # Treat untested links as healthy until proven offline
                is_healthy = True if (h is None or h.last_checked == 0.0) else h.online
                endpoints[key] = LinkEndpoint(
                    key=key,
                    name=adapter.name,
                    ipv4=adapter.ipv4,
                    healthy=is_healthy,
                )
        self.proxy.update_links(endpoints)

    def _get_monitor_endpoints(self) -> Dict[str, Optional[str]]:
        eth = self.get_adapter("ethernet")
        wifi = self.get_adapter("wifi")
        return {
            "ethernet": eth.ipv4 if (eth and eth.is_up) else None,
            "wifi": wifi.ipv4 if (wifi and wifi.is_up) else None,
        }

    def _get_adapter_indices(self) -> Dict[str, Optional[int]]:
        eth = self.get_adapter("ethernet")
        wifi = self.get_adapter("wifi")
        return {
            "ethernet": eth.if_index if (eth and eth.is_up) else None,
            "wifi": wifi.if_index if (wifi and wifi.is_up) else None,
        }

    def _handle_health_update(self, snapshot: Dict[str, LinkHealth]) -> None:
        for key, health in snapshot.items():
            self.proxy.set_link_health(key, health.online)

        # Periodically auto-detect newly connected/reconnected networks (every ~12s)
        now = time.time()
        if not self.demo_mode and (now - self._last_adapter_scan_ts >= 12.0):
            self._last_adapter_scan_ts = now
            try:
                self.refresh_adapters()
            except Exception:
                pass

        # Gaming Stability mode: lock onto the highest-stability link with anti-flap hysteresis
        if self.current_mode == MODE_GAMING and (now - self._last_failover_ts >= 15.0):
            eth_h = snapshot.get("ethernet")
            wifi_h = snapshot.get("wifi")
            current_key = self.gaming_active_link
            best_key = self._pick_most_stable_link(eth_h, wifi_h)

            if best_key is not None and best_key != current_key:
                cur_h = snapshot.get(current_key) if current_key else None
                best_h = snapshot.get(best_key)
                should_switch = False
                reason = ""
                if cur_h is None or not cur_h.online:
                    if cur_h is None or cur_h.consecutive_failures >= 2:
                        should_switch = True
                        reason = f"{current_key or 'previous link'} went offline"
                elif best_h is not None:
                    # Only switch mid-session if current link is clearly unstable (loss >= 20% or score gap >= 22)
                    if cur_h.loss_pct >= 20.0 and best_h.loss_pct < cur_h.loss_pct:
                        should_switch = True
                        reason = f"{current_key} packet loss hit {cur_h.loss_pct:.0f}%"
                    elif (best_h.stability_score - cur_h.stability_score) >= 22.0:
                        should_switch = True
                        reason = (
                            f"{best_key} stability ({best_h.stability_score:.0f}) beat "
                            f"{current_key} ({cur_h.stability_score:.0f})"
                        )

                if should_switch:
                    self._last_failover_ts = now
                    try:
                        self._apply_direct_link_priority(best_key)
                        self.gaming_active_link = best_key
                        self.refresh_adapters()
                        self.log(f"Gaming Stability switched to {best_key.upper()} ({reason}).")
                    except Exception as exc:
                        self.log(f"Gaming Stability switch failed: {exc}")

        elif self.config.auto_failover and self.current_mode in (MODE_ETHERNET, MODE_WIFI):
            if now - self._last_failover_ts >= 10.0:
                active_key = self.current_mode
                backup_key = MODE_WIFI if active_key == MODE_ETHERNET else MODE_ETHERNET
                active_health = snapshot.get(active_key)
                backup_health = snapshot.get(backup_key)
                if (
                    active_health
                    and not active_health.online
                    and active_health.consecutive_failures >= self.config.failover_threshold
                    and backup_health
                    and backup_health.online
                ):
                    self._last_failover_ts = now
                    self.log(
                        f"Auto-failover triggered: {active_key} failed {active_health.consecutive_failures} checks; "
                        f"switching to {backup_key}."
                    )
                    try:
                        self.set_mode(backup_key)
                    except Exception as exc:
                        self.log(f"Auto-failover failed: {exc}")

        self._notify()

    def _pick_most_stable_link(
        self,
        eth_h: Optional[LinkHealth],
        wifi_h: Optional[LinkHealth],
    ) -> Optional[str]:
        eth = self.get_adapter("ethernet")
        wifi = self.get_adapter("wifi")
        eth_up = bool(eth and eth.is_up)
        wifi_up = bool(wifi and wifi.is_up)

        eth_online = bool(eth_h and eth_h.online) if (eth_h and eth_h.last_checked > 0) else eth_up
        wifi_online = bool(wifi_h and wifi_h.online) if (wifi_h and wifi_h.last_checked > 0) else wifi_up

        if eth_online and not wifi_online:
            return "ethernet"
        if wifi_online and not eth_online:
            return "wifi"
        if not eth_online and not wifi_online:
            return "ethernet" if eth_up else ("wifi" if wifi_up else None)

        eth_score = eth_h.stability_score if (eth_h and eth_h.last_checked > 0) else 95.0
        wifi_score = wifi_h.stability_score if (wifi_h and wifi_h.last_checked > 0) else 85.0
        return "ethernet" if eth_score >= wifi_score else "wifi"

    def _apply_direct_link_priority(self, primary_key: str) -> None:
        """Apply direct Windows kernel priority (no proxy) favoring primary_key while keeping backup warm."""
        eth = self.get_adapter("ethernet")
        wifi = self.get_adapter("wifi")
        primary = eth if primary_key == "ethernet" else wifi
        secondary = wifi if primary_key == "ethernet" else eth
        if primary is None:
            raise RuntimeError(f"No {primary_key} adapter available.")
        if primary.status.lower() == "disabled":
            self.backend.set_adapter_enabled(primary.name, True)
        self.backend.set_interface_metric(primary.if_index, PRIMARY_METRIC)
        if secondary is not None:
            if secondary.status.lower() == "disabled":
                self.backend.set_adapter_enabled(secondary.name, True)
            self.backend.set_interface_metric(secondary.if_index, SECONDARY_METRIC)

    def set_mode(self, mode: str) -> None:
        """Switch active network mode: 'ethernet', 'wifi', 'combined', 'gaming', or 'default'."""
        if mode not in (MODE_ETHERNET, MODE_WIFI, MODE_COMBINED, MODE_GAMING, MODE_DEFAULT):
            raise ValueError(f"Unsupported mode: {mode}")

        with self._lock:
            eth = self.get_adapter("ethernet")
            wifi = self.get_adapter("wifi")

            if mode == MODE_DEFAULT:
                self._restore_system_proxy()
                if self.proxy.is_running:
                    self.proxy.stop()
                    self.log("Stopped local load-balancing proxy.")
                for adapter in (eth, wifi):
                    if adapter is not None:
                        if adapter.status.lower() == "disabled":
                            self.backend.set_adapter_enabled(adapter.name, True)
                        self.backend.reset_interface_metric(adapter.if_index)
                self.current_mode = MODE_DEFAULT
                self.gaming_active_link = None
                self.log("Restored Windows default automatic metrics on both adapters.")
                self.refresh_adapters()
                return

            if eth is None and wifi is None:
                raise RuntimeError("No network adapters selected. Click Refresh Adapters first.")

            if mode == MODE_GAMING:
                self._restore_system_proxy()
                if self.proxy.is_running:
                    self.proxy.stop()
                    self.log("Stopped local proxy for direct low-latency gaming routing.")

                # Ensure both adapters are enabled so we can monitor & keep backup warm
                for adapter in (eth, wifi):
                    if adapter is not None and adapter.status.lower() == "disabled":
                        self.backend.set_adapter_enabled(adapter.name, True)

                snapshot = self.monitor.get_snapshot()
                best_key = self._pick_most_stable_link(snapshot.get("ethernet"), snapshot.get("wifi"))
                if best_key is None:
                    raise RuntimeError("No active network adapters found for Gaming Stability mode.")

                self._apply_direct_link_priority(best_key)
                self.current_mode = MODE_GAMING
                self.gaming_active_link = best_key
                self._last_failover_ts = time.time()
                self.log(
                    f"Switched to GAMING STABILITY mode — locked onto {best_key.upper()} "
                    f"(direct OS route, lowest jitter/loss, warm backup ready)."
                )
                self.refresh_adapters()
                return

            self.gaming_active_link = None

            if mode == MODE_ETHERNET:
                if eth is None:
                    raise RuntimeError("No Ethernet adapter selected.")
                self._restore_system_proxy()
                if self.proxy.is_running:
                    self.proxy.stop()
                    self.log("Stopped local proxy.")

                if eth.status.lower() == "disabled":
                    self.backend.set_adapter_enabled(eth.name, True)
                self.backend.set_interface_metric(eth.if_index, PRIMARY_METRIC)

                if wifi is not None:
                    if self.config.switch_strategy == "strict":
                        self.backend.set_adapter_enabled(wifi.name, False)
                    else:
                        if wifi.status.lower() == "disabled":
                            self.backend.set_adapter_enabled(wifi.name, True)
                        self.backend.set_interface_metric(wifi.if_index, SECONDARY_METRIC)

                self.current_mode = MODE_ETHERNET
                self.log(
                    f"Switched to ETHERNET ONLY ({eth.name}) via "
                    f"{'strict disable' if self.config.switch_strategy == 'strict' else 'route metric'}."
                )

            elif mode == MODE_WIFI:
                if wifi is None:
                    raise RuntimeError("No Wi-Fi adapter selected.")
                self._restore_system_proxy()
                if self.proxy.is_running:
                    self.proxy.stop()
                    self.log("Stopped local proxy.")

                if wifi.status.lower() == "disabled":
                    self.backend.set_adapter_enabled(wifi.name, True)
                self.backend.set_interface_metric(wifi.if_index, PRIMARY_METRIC)

                if eth is not None:
                    if self.config.switch_strategy == "strict":
                        self.backend.set_adapter_enabled(eth.name, False)
                    else:
                        if eth.status.lower() == "disabled":
                            self.backend.set_adapter_enabled(eth.name, True)
                        self.backend.set_interface_metric(eth.if_index, SECONDARY_METRIC)

                self.current_mode = MODE_WIFI
                self.log(
                    f"Switched to WI-FI ONLY ({wifi.name}) via "
                    f"{'strict disable' if self.config.switch_strategy == 'strict' else 'route metric'}."
                )

            elif mode == MODE_COMBINED:
                for adapter in (eth, wifi):
                    if adapter is not None:
                        if adapter.status.lower() == "disabled":
                            self.backend.set_adapter_enabled(adapter.name, True)
                        self.backend.set_interface_metric(adapter.if_index, COMBINED_METRIC)

                self.refresh_adapters()
                self.proxy.update_policy(self.config.balance_policy, self.config.ethernet_weight)
                self._sync_proxy_links()
                if not self.proxy.is_running:
                    self.proxy.start()
                if self.config.apply_system_proxy:
                    self._enable_system_proxy()

                self.current_mode = MODE_COMBINED
                self.log(
                    f"Switched to COMBINED mode (policy={self.config.balance_policy}, "
                    f"split={self.config.ethernet_weight}% Eth / {100 - self.config.ethernet_weight}% Wi-Fi)."
                )

        self.refresh_adapters()

    def _enable_system_proxy(self) -> None:
        if not self._we_modified_system_proxy:
            self._saved_system_proxy = self.backend.get_system_proxy()
        server = f"127.0.0.1:{self.proxy.bound_http_port}"
        self.backend.set_system_proxy(enabled=True, server=server)
        self._we_modified_system_proxy = True
        self.log(f"Applied Windows system HTTP proxy -> {server}")

    def _restore_system_proxy(self) -> None:
        if not self._we_modified_system_proxy:
            return
        prev = self._saved_system_proxy or {"enabled": False, "server": "", "override": ""}
        try:
            self.backend.set_system_proxy(
                enabled=bool(prev.get("enabled", False)),
                server=str(prev.get("server", "")),
                override=str(prev.get("override", "")),
            )
            self.log("Restored original Windows system proxy settings.")
        except Exception as exc:
            self.log(f"Warning: could not restore system proxy: {exc}")
        finally:
            self._we_modified_system_proxy = False
            self._saved_system_proxy = None

    def get_proxy_stats(self) -> Dict[str, LinkStats]:
        return self.proxy.get_stats()

    def get_health_snapshot(self) -> Dict[str, LinkHealth]:
        return self.monitor.get_snapshot()

    def get_telemetry_snapshot(self) -> Dict[str, LinkTelemetry]:
        return self.telemetry.get_snapshot()

    def start_background_services(self) -> None:
        self.refresh_adapters()
        self.monitor.start()
        self.telemetry.start()

    def shutdown(self) -> None:
        """Cleanly stop background threads and restore system proxy if we changed it."""
        self.telemetry.stop()
        self.monitor.stop()
        self._restore_system_proxy()
        if self.proxy.is_running:
            self.proxy.stop()
