"""Unit and integration tests for NetSwitcher."""

from __future__ import annotations

import http.server
import socket
import struct
import threading
import time
from pathlib import Path

import pytest

from net_switcher.adapters import MockNetworkBackend, classify_adapter
from net_switcher.config import AppConfig
from net_switcher.controller import (
    COMBINED_METRIC,
    MODE_COMBINED,
    MODE_DEFAULT,
    MODE_ETHERNET,
    MODE_GAMING,
    MODE_WIFI,
    PRIMARY_METRIC,
    SECONDARY_METRIC,
    NetSwitcherController,
)
from net_switcher.proxy import LinkEndpoint, LinkSelector, MultiLinkProxyServer


# ---------------------------------------------------------------------------
# 1. Adapter classification & config tests
# ---------------------------------------------------------------------------
def test_classify_adapter():
    assert classify_adapter("Ethernet", "Realtek PCIe GbE Family Controller", "802.3") == "ethernet"
    assert classify_adapter("Wi-Fi", "Intel(R) Wi-Fi 6 AX201", "Native 802.11") == "wifi"
    assert classify_adapter("vEthernet (WSL)", "Hyper-V Virtual Ethernet Adapter", "802.3") == "other"
    assert classify_adapter("Tailscale", "Tailscale Tunnel", "") == "other"


def test_config_save_and_load(tmp_path: Path):
    cfg_path = tmp_path / "config.json"
    cfg = AppConfig(
        ethernet_adapter="Ethernet 2",
        wifi_adapter="Wi-Fi",
        switch_strategy="strict",
        balance_policy="weighted",
        ethernet_weight=70,
        apply_system_proxy=True,
    )
    cfg.save(cfg_path)
    loaded = AppConfig.load(cfg_path)
    assert loaded == cfg


# ---------------------------------------------------------------------------
# 2. Controller mode switching & failover tests
# ---------------------------------------------------------------------------
def _make_controller(tmp_path: Path, probe_fn=None) -> tuple[NetSwitcherController, MockNetworkBackend]:
    backend = MockNetworkBackend()
    cfg = AppConfig(
        http_proxy_port=0,
        socks_proxy_port=0,
        ethernet_pin_port=0,
        wifi_pin_port=0,
        failover_threshold=2,
    )
    # Prevent tests from overwriting project config.json
    cfg.save = lambda path=tmp_path / "cfg.json": AppConfig.save(cfg, path)  # type: ignore[method-assign]
    ctrl = NetSwitcherController(
        backend=backend,
        config=cfg,
        demo_mode=True,
        probe_fn=probe_fn,
    )
    ctrl.refresh_adapters()
    return ctrl, backend


def test_metric_switching_and_reset(tmp_path: Path):
    ctrl, backend = _make_controller(tmp_path)
    try:
        ctrl.set_mode(MODE_ETHERNET)
        assert ctrl.current_mode == MODE_ETHERNET
        eth = ctrl.get_adapter("ethernet")
        wifi = ctrl.get_adapter("wifi")
        assert eth is not None and eth.metric == PRIMARY_METRIC and not eth.auto_metric
        assert wifi is not None and wifi.metric == SECONDARY_METRIC and wifi.status == "Up"

        ctrl.set_mode(MODE_WIFI)
        assert ctrl.current_mode == MODE_WIFI
        eth = ctrl.get_adapter("ethernet")
        wifi = ctrl.get_adapter("wifi")
        assert wifi is not None and wifi.metric == PRIMARY_METRIC
        assert eth is not None and eth.metric == SECONDARY_METRIC

        ctrl.set_mode(MODE_DEFAULT)
        assert ctrl.current_mode == MODE_DEFAULT
        eth = ctrl.get_adapter("ethernet")
        wifi = ctrl.get_adapter("wifi")
        assert eth is not None and eth.auto_metric is True
        assert wifi is not None and wifi.auto_metric is True
    finally:
        ctrl.shutdown()


def test_strict_disable_switching(tmp_path: Path):
    ctrl, _backend = _make_controller(tmp_path)
    try:
        ctrl.update_settings(switch_strategy="strict")
        ctrl.set_mode(MODE_ETHERNET)
        assert ctrl.get_adapter("ethernet").status == "Up"
        assert ctrl.get_adapter("wifi").status == "Disabled"

        ctrl.set_mode(MODE_WIFI)
        assert ctrl.get_adapter("wifi").status == "Up"
        assert ctrl.get_adapter("ethernet").status == "Disabled"

        ctrl.set_mode(MODE_DEFAULT)
        assert ctrl.get_adapter("ethernet").status == "Up"
        assert ctrl.get_adapter("wifi").status == "Up"
    finally:
        ctrl.shutdown()


def test_combined_mode_proxy_and_system_proxy_restore(tmp_path: Path):
    ctrl, backend = _make_controller(tmp_path)
    backend.proxy_state = {"enabled": False, "server": "old.proxy:8080", "override": "<local>"}
    try:
        ctrl.update_settings(apply_system_proxy=True)
        ctrl.set_mode(MODE_COMBINED)

        assert ctrl.current_mode == MODE_COMBINED
        assert ctrl.proxy.is_running is True
        assert ctrl.get_adapter("ethernet").metric == COMBINED_METRIC
        assert ctrl.get_adapter("wifi").metric == COMBINED_METRIC
        assert backend.proxy_state["enabled"] is True
        assert backend.proxy_state["server"] == f"127.0.0.1:{ctrl.proxy.bound_http_port}"

        # Switching away must stop proxy & restore previous Windows proxy state
        ctrl.set_mode(MODE_ETHERNET)
        assert ctrl.proxy.is_running is False
        assert backend.proxy_state["enabled"] is False
        assert backend.proxy_state["server"] == "old.proxy:8080"
    finally:
        ctrl.shutdown()


def test_auto_failover_switches_when_primary_fails(tmp_path: Path):
    # Give adapters distinct mock IPs so the probe can tell them apart
    state = {"eth_ok": True, "wifi_ok": True}

    def fake_probe(ip: str):
        if ip == "10.0.0.1":
            return (True, 12.0, "") if state["eth_ok"] else (False, None, "timeout")
        return (True, 35.0, "") if state["wifi_ok"] else (False, None, "timeout")

    ctrl, backend = _make_controller(tmp_path, probe_fn=fake_probe)
    backend.adapters[0].ipv4 = "10.0.0.1"
    backend.adapters[1].ipv4 = "10.0.0.2"
    ctrl.refresh_adapters()

    try:
        ctrl.set_mode(MODE_ETHERNET)
        ctrl.monitor.check_once()
        assert ctrl.current_mode == MODE_ETHERNET

        # Drop Ethernet for 2 consecutive checks (threshold=2)
        state["eth_ok"] = False
        ctrl.monitor.check_once()
        assert ctrl.current_mode == MODE_ETHERNET  # 1 failure: not yet
        ctrl.monitor.check_once()
        assert ctrl.current_mode == MODE_WIFI  # 2 failures: failed over to Wi-Fi!
    finally:
        ctrl.shutdown()


# ---------------------------------------------------------------------------
# 3. LinkSelector policy tests
# ---------------------------------------------------------------------------
def test_link_selector_policies():
    sel = LinkSelector(policy="sticky_host", ethernet_weight=50)
    sel.update_links(
        {
            "ethernet": LinkEndpoint("ethernet", "Ethernet", "10.0.0.1", healthy=True),
            "wifi": LinkEndpoint("wifi", "Wi-Fi", "10.0.0.2", healthy=True),
        }
    )

    # Sticky host: same host always gets same primary interface
    first_choice = sel.choose("example.com")[0].key
    for _ in range(10):
        assert sel.choose("example.com")[0].key == first_choice

    # Round-robin alternates cleanly
    sel.update_policy("round_robin", 50)
    seq = [sel.choose("any.host")[0].key for _ in range(4)]
    assert seq[0] != seq[1] and seq[0] == seq[2] and seq[1] == seq[3]

    # Weighted 70/30 across 10 calls gives exactly 7 ethernet, 3 wifi
    sel.update_policy("weighted", 70)
    picks = [sel.choose("any.host")[0].key for _ in range(10)]
    assert picks.count("ethernet") == 7
    assert picks.count("wifi") == 3

    # Unhealthy link is skipped automatically
    sel.set_health("ethernet", False)
    assert sel.choose("any.host")[0].key == "wifi"

    # Pinned link ignores balancing
    assert sel.choose("any.host", pinned_key="ethernet")[0].key == "ethernet"


# ---------------------------------------------------------------------------
# 4. Live end-to-end proxy integration tests (HTTP, HTTPS CONNECT, SOCKS5, Pinned)
# ---------------------------------------------------------------------------
class _HelloHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"HELLO:{self.path}".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


@pytest.fixture()
def local_http_server():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _HelloHandler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield "127.0.0.1", port
    server.shutdown()
    server.server_close()


def test_proxy_http_connect_socks5_and_pinned(local_http_server):
    target_host, target_port = local_http_server
    proxy = MultiLinkProxyServer(
        host="127.0.0.1",
        http_port=0,
        socks_port=0,
        ethernet_pin_port=0,
        wifi_pin_port=0,
        policy="round_robin",
        ethernet_weight=50,
    )
    proxy.update_links(
        {
            "ethernet": LinkEndpoint("ethernet", "Ethernet", "127.0.0.1", healthy=True),
            "wifi": LinkEndpoint("wifi", "Wi-Fi", "127.0.0.1", healthy=True),
        }
    )
    proxy.start()
    try:
        # A. Plain HTTP request through Combined HTTP proxy
        with socket.create_connection(("127.0.0.1", proxy.bound_http_port), timeout=5) as s:
            req = (
                f"GET http://{target_host}:{target_port}/plain HTTP/1.1\r\n"
                f"Host: {target_host}:{target_port}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode()
            s.sendall(req)
            resp = b""
            while chunk := s.recv(4096):
                resp += chunk
            assert b"200 OK" in resp
            assert b"HELLO:/plain" in resp

        # B. CONNECT tunnel through Combined HTTP proxy
        with socket.create_connection(("127.0.0.1", proxy.bound_http_port), timeout=5) as s:
            s.sendall(f"CONNECT {target_host}:{target_port} HTTP/1.1\r\nHost: {target_host}\r\n\r\n".encode())
            banner = s.recv(4096)
            assert b"200 Connection Established" in banner
            s.sendall(f"GET /tunnel HTTP/1.1\r\nHost: {target_host}\r\nConnection: close\r\n\r\n".encode())
            resp = b""
            while chunk := s.recv(4096):
                resp += chunk
            assert b"HELLO:/tunnel" in resp

        # C. SOCKS5 CONNECT through Combined SOCKS5 proxy
        with socket.create_connection(("127.0.0.1", proxy.bound_socks_port), timeout=5) as s:
            s.sendall(b"\x05\x01\x00")
            assert s.recv(2) == b"\x05\x00"
            req = b"\x05\x01\x00\x01" + socket.inet_aton(target_host) + struct.pack("!H", target_port)
            s.sendall(req)
            rep = s.recv(10)
            assert rep[:2] == b"\x05\x00"
            s.sendall(f"GET /socks5 HTTP/1.1\r\nHost: {target_host}\r\nConnection: close\r\n\r\n".encode())
            resp = b""
            while chunk := s.recv(4096):
                resp += chunk
            assert b"HELLO:/socks5" in resp

        # D. Pinned Wi-Fi proxy port explicitly increments Wi-Fi stats
        before_wifi = proxy.get_stats()["wifi"].total_connections
        with socket.create_connection(("127.0.0.1", proxy.bound_wifi_pin_port), timeout=5) as s:
            s.sendall(
                f"GET http://{target_host}:{target_port}/pinned HTTP/1.1\r\n"
                f"Host: {target_host}:{target_port}\r\nConnection: close\r\n\r\n".encode()
            )
            resp = b""
            while chunk := s.recv(4096):
                resp += chunk
            assert b"HELLO:/pinned" in resp

        # Give stats a moment to finalize after socket close
        time.sleep(0.05)
        stats = proxy.get_stats()
        assert stats["ethernet"].total_connections >= 1
        assert stats["wifi"].total_connections >= before_wifi + 1
        assert (stats["ethernet"].bytes_recv + stats["wifi"].bytes_recv) > 0
    finally:
        proxy.stop()


def test_throughput_monitor_calculates_mbps():
    from net_switcher.telemetry import ThroughputMonitor

    counter = {"rx": 1_000_000, "tx": 500_000}

    def fake_reader(_if_index: int):
        return counter["rx"], counter["tx"]

    mon = ThroughputMonitor(
        get_if_indices=lambda: {"ethernet": 10, "wifi": None},
        demo_mode=False,
        reader_fn=fake_reader,
    )
    mon.sample_once()  # Baseline sample
    time.sleep(0.12)
    counter["rx"] += 1_250_000  # 10 megabits in ~0.12s -> ~83 Mbps
    counter["tx"] += 125_000
    snap = mon.sample_once()
    assert snap["ethernet"].down_mbps > 10.0
    assert snap["ethernet"].up_mbps > 1.0
    assert snap["ethernet"].peak_down_mbps == snap["ethernet"].down_mbps
    assert snap["wifi"].down_mbps == 0.0


def test_gaming_stability_mode_auto_picks_steadier_link(tmp_path: Path):
    state = {"eth_ok": True, "eth_lat": 14.0, "wifi_ok": True, "wifi_lat": 48.0}

    def fake_probe(ip: str):
        if ip == "10.0.0.1":
            return (state["eth_ok"], state["eth_lat"] if state["eth_ok"] else None, "")
        return (state["wifi_ok"], state["wifi_lat"] if state["wifi_ok"] else None, "")

    ctrl, backend = _make_controller(tmp_path, probe_fn=fake_probe)
    backend.adapters[0].ipv4 = "10.0.0.1"
    backend.adapters[1].ipv4 = "10.0.0.2"
    ctrl.refresh_adapters()
    try:
        ctrl.monitor.check_once()
        ctrl.set_mode(MODE_GAMING)
        assert ctrl.current_mode == MODE_GAMING
        assert ctrl.gaming_active_link == "ethernet"
        assert ctrl.proxy.is_running is False
        assert ctrl.get_adapter("ethernet").metric == PRIMARY_METRIC
        assert ctrl.get_adapter("wifi").metric == SECONDARY_METRIC

        # Simulate Ethernet dropping completely after cooldown expires
        ctrl._last_failover_ts = 0.0
        state["eth_ok"] = False
        ctrl.monitor.check_once()
        ctrl.monitor.check_once()
        assert ctrl.gaming_active_link == "wifi"
        assert ctrl.get_adapter("wifi").metric == PRIMARY_METRIC
    finally:
        ctrl.shutdown()


