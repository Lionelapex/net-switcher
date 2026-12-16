"""Feature tests. Only use isolated loops, simulated probes and temporary files."""

import asyncio
from datetime import date
from pathlib import Path
import socket
import sys
import threading
import time
from unittest.mock import Mock

import pytest

from net_switcher.adapters import MockNetworkBackend
from net_switcher.config import AppConfig, parse_rules
from net_switcher.controller import NetSwitcherController
from net_switcher.diagnostics import diagnose
from net_switcher.monitor import HealthMonitor, LinkHealth
from net_switcher.proxy import LinkStats
from net_switcher.state import History, Recovery, billing_period
from net_switcher.telemetry import LinkTelemetry
from net_switcher.traffic import adaptive_split, host_rule


@pytest.fixture
def setup(tmp_path):
    cfg = AppConfig(http_proxy_port=0, socks_proxy_port=0, ethernet_pin_port=0, wifi_pin_port=0)
    cfg.save = lambda: AppConfig.save(cfg, tmp_path / "config.json")
    backend = MockNetworkBackend()
    ctrl = NetSwitcherController(backend, cfg, demo_mode=True)
    ctrl.refresh_adapters()
    yield ctrl, backend
    ctrl.shutdown()


def test_profile_persistence_and_activation(setup, tmp_path):
    c, b = setup
    p = c.profile("Downloading")
    p.update(ethernet_weight=73)
    c.save_profile("Downloading", p)
    assert AppConfig.load(tmp_path / "config.json").profiles["Downloading"]["ethernet_weight"] == 73
    c.apply_profile("Downloading")
    assert c.current_mode == "combined" and c.proxy.is_running
    assert b.proxy_state["enabled"] and c.proxy.selector.policy == "adaptive"
    c.apply_profile("Gaming")
    assert not b.proxy_state["enabled"] and not c.proxy.is_running
    assert c.current_mode == "gaming" and c.config.preference == "best"


def test_profile_apply_error_restores_settings(setup, monkeypatch):
    c, b = setup
    original = c.config.balance_policy
    monkeypatch.setattr(c.proxy, "start", Mock(side_effect=OSError("port unavailable")))
    with pytest.raises(OSError):
        c.apply_profile("Downloading")
    assert c.config.balance_policy == original
    assert not c.config.apply_system_proxy
    assert not c.recovery.data


def test_automatic_return_only_after_stable_interval(setup):
    c, b = setup
    b.adapters[0].ipv4 = "10.0.0.1"
    failed = set()
    c.monitor._probe_fn = lambda ip: (ip not in failed, 10, "")
    c.set_mode("ethernet")
    failed.add("10.0.0.1")
    for _ in range(3):
        c.monitor.check_once()
    assert c.current_mode == "wifi"
    failed.clear()
    for _ in range(12):
        c.monitor.check_once()
    assert c.current_mode == "wifi"
    c.monitor._health["ethernet"].healthy_since -= 35
    c._last_failover_ts -= 35
    c.monitor.check_once()
    assert c.current_mode == "ethernet"
    assert "stable" in c.reason


def test_gaming_bias_and_no_flapping(setup):
    c, b = setup
    b.adapters[1].ipv4 = "10.0.0.2"
    c.refresh_adapters()
    c.update_settings(preference="wifi")
    c.monitor.check_once()
    c.set_mode("gaming")
    assert c.gaming_active_link == "wifi"
    c._last_failover_ts -= 60
    c.monitor._probe_fn = lambda ip: (True, 220 if ip.endswith(".2") else 14, "")
    c.monitor.check_once()
    assert c.gaming_active_link == "wifi"
    for _ in range(3):
        c.monitor.check_once()
    assert c.gaming_active_link == "ethernet"


def test_parallel_health_checks():
    gate = threading.Barrier(2, timeout=2)
    def probe(ip):
        gate.wait()
        return True, 15, ""
    mon = HealthMonitor(lambda: {"ethernet": "a", "wifi": "b"}, lambda s: None, probe_fn=probe)
    try:
        assert all(h.online for h in mon.check_once().values())
    finally:
        mon.stop()


def test_usage_ledger_and_billing_boundary(tmp_path):
    assert billing_period(15, date(2027, 1, 3)) == "2026-12-15"
    h = History(True, folder=tmp_path)
    h.add("wifi", 800, 40)
    h.add("ethernet", 99, 1)
    h.event("quality")
    h.flush()
    h = History(True, folder=tmp_path)
    assert h.usage(1) == {"ethernet": 100, "wifi": 840}
    assert h.events()[0].endswith("quality")
    h.reset_wifi(1)
    assert h.usage(1) == {"ethernet": 100, "wifi": 0}


def test_usage_blocks_pinned_wifi_and_restores_after_reset(setup):
    c, b = setup
    c.update_settings(wifi_limit_gb=1)
    c.set_mode("combined")
    c.history.add("wifi", 900_000_000, 0)
    c.monitor.check_once()
    assert "80%" in c._last_notice
    c.history.add("wifi", 100_000_000, 0)
    c.monitor.check_once()
    assert c.proxy.selector.choose("example.com", "wifi") == []
    assert c.get_adapter("ethernet").metric == 5
    with pytest.raises(RuntimeError, match="limit"):
        c.set_mode("wifi")
    c.history.reset_wifi(1)
    c.monitor.check_once()
    assert c.proxy.selector.choose("example.com", "wifi")[0].key == "wifi"
    assert c.get_adapter("ethernet").metric == 15


def test_disk_recovery_preserves_custom_manual_metric(setup, tmp_path):
    c, b = setup
    path = tmp_path / "recovery.json"
    c.recovery = Recovery(b, True, path=path)
    b.set_interface_metric(10, 72)
    c.update_settings(apply_system_proxy=True)
    c.set_mode("combined")
    assert path.exists()
    c.proxy.stop()
    restarted = NetSwitcherController(b, c.config, demo_mode=True)
    restarted.recovery = Recovery(b, True, path=path)
    restarted.set_mode("default")
    assert b.adapters[0].metric == 72 and not b.adapters[0].auto_metric
    assert b.adapters[1].auto_metric
    assert not b.proxy_state["enabled"]
    assert not path.exists()


def test_adaptive_scores_respond_to_load_and_outages(setup):
    c, _ = setup
    devices = {k: c.get_adapter(k) for k in ("ethernet", "wifi")}
    stats = {k: LinkStats() for k in devices}
    h = {k: LinkHealth(k, True, 20, 0, last_checked=1) for k in devices}
    t = {k: LinkTelemetry(k, peak_down_mbps=100) for k in devices}
    assert adaptive_split(devices, h, t, stats, 50) == 50
    stats["ethernet"].active_connections = 10
    t["ethernet"].down_mbps = 95
    assert adaptive_split(devices, h, t, stats, 50) < 40
    h["wifi"].online = False
    assert adaptive_split(devices, h, t, stats, 50) == 100


def test_rules_match_names_and_specific_sites(setup, monkeypatch):
    c, _ = setup
    rules = parse_rules("app:Browser.exe = wifi\nhost:example.com = ethernet\nhost:video.example.com = auto")
    assert host_rule("mail.example.com", rules) == "ethernet"
    assert host_rule("notexample.com", rules) is None
    c.proxy.set_controls(rules, set(), {})
    monkeypatch.setattr("net_switcher.proxy.client_name", lambda peer: "browser.exe")
    writer = Mock()
    async def check():
        assert await c.proxy._route(writer, "news.local", None) == "wifi"
        assert await c.proxy._route(writer, "mail.example.com", None) == "ethernet"
        assert await c.proxy._route(writer, "video.example.com", None) is None
        assert await c.proxy._route(writer, "news.local", "ethernet") == "ethernet"
    asyncio.run(check())


@pytest.mark.parametrize("setting", [
    {"cycle_day": 29}, {"wifi_mbps": -1}, {"rules": "bad entry"},
    {"wifi_limit_gb": float("nan")}, {"return_after_sec": 5},
])
def test_bad_input_does_not_change_config(setup, setting):
    c, _ = setup
    with pytest.raises(ValueError):
        c.update_settings(**setting)
    assert c.config.wifi_limit_gb == 0 and c.config.cycle_day == 1 and c.config.rules == ""


def test_diagnostics_use_no_external_hosts_in_demo(setup):
    c, b = setup
    result = diagnose(c)
    assert "Simulated lookup passed" in result and "Router" in result
    assert not b.history


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process lookup")
def test_real_loopback_app_assignment_and_stream_limit(setup):
    import psutil
    c, _ = setup
    c.update_settings(rules=f"app:{psutil.Process().name()} = wifi", wifi_mbps=1.0, ethernet_weight=100)
    c.set_mode("combined")
    with socket.socket() as origin:
        origin.bind(("127.0.0.1", 0))
        origin.listen()
        origin.settimeout(3)
        with socket.create_connection(("127.0.0.1", c.proxy.bound_http_port), timeout=4) as client:
            address = "127.0.0.1:%d" % origin.getsockname()[1]
            client.sendall(f"CONNECT {address} HTTP/1.1\r\nHost: {address}\r\n\r\n".encode())
            peer, _ = origin.accept()
            with peer:
                assert b"200" in client.recv(512)
                start = time.monotonic()
                peer.sendall(b"x" * 128000)
                size = 0
                while size < 128000:
                    block = client.recv(65536)
                    assert block
                    size += len(block)
                assert time.monotonic() - start >= .60
                assert c.proxy.get_stats()["wifi"].total_connections == 1
                c.proxy.set_controls({}, {"wifi"}, {})
                assert not client.recv(1)


def test_restore_requires_readback_and_keeps_journal(setup, monkeypatch):
    c, b = setup
    c.set_mode("ethernet")
    with monkeypatch.context() as m:
        m.setattr(b, "reset_interface_metric", lambda index: None)
        with pytest.raises(RuntimeError, match="verify"):
            c.set_mode("default")
    assert c.recovery.data
    c.set_mode("default")
    assert not c.recovery.data and all(a.auto_metric for a in b.adapters)


def test_disconnected_adapter_recovery_is_retryable(setup):
    c, b = setup
    c.set_mode("wifi")
    missing = b.adapters.pop()
    with pytest.raises(RuntimeError, match="Reconnect"):
        c.set_mode("default")
    assert c.recovery.data
    b.adapters.append(missing)
    c.set_mode("default")
    assert all(a.auto_metric for a in b.adapters)


def test_strict_strategy_turns_off_failover_and_rejects_conflict(setup):
    c, b = setup
    c.update_settings(switch_strategy="strict")
    assert not c.config.auto_failover
    with pytest.raises(ValueError, match="Fast Metric"):
        c.update_settings(auto_failover=True)
    assert not b.history


def test_round_robin_ignores_last_manual_slider_position(setup):
    c, _ = setup
    c.update_settings(balance_policy="round_robin", ethernet_weight=100)
    sel = c.proxy.selector
    assert sel.choose("a")[0].key != sel.choose("b")[0].key
