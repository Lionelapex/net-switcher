"""NetSwitcher regression tests for the issues reproduced on commit 6e63ead.

From the net-switcher source folder, run

    python -B -m pytest -q -p no:cacheprovider tests/test_netswitcher_reliability.py

Tests use mock adapters, simulated probes, isolated settings and ephemeral
loopback ports. No administrator privileges or external connection needed.
"""

import socket
from contextlib import suppress

import pytest

from net_switcher.adapters import MockNetworkBackend
from net_switcher.config import AppConfig
from net_switcher.controller import NetSwitcherController
from net_switcher.proxy import LinkEndpoint, MultiLinkProxyServer


@pytest.fixture
def make_controller(tmp_path, monkeypatch):
    """Keep all test-owned state in memory or in pytest's temporary folder."""
    controllers = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    def make(backend=None, **settings):
        if backend is None:
            backend = MockNetworkBackend()
            backend.adapters[0].ipv4 = "10.0.0.1"
            backend.adapters[1].ipv4 = "10.0.0.2"
        options = dict(http_proxy_port=0, socks_proxy_port=0, ethernet_pin_port=0,
                       wifi_pin_port=0, auto_failover=False)
        options.update(settings)
        config = AppConfig(**options)
        config.save = lambda *args, **kw: AppConfig.save(config, tmp_path / "prefs.json")
        controller = NetSwitcherController(backend=backend, config=config, demo_mode=True)
        controllers.append(controller)
        controller.refresh_adapters()
        return controller, backend

    yield make
    for controller in reversed(controllers):
        controller.shutdown()


def network_state(backend):
    return [(a.name, a.status, a.auto_metric, a.metric) for a in backend.adapters]


def test_strict_must_keep_working_line_if_target_disconnected(make_controller):
    ctrl, backend = make_controller(switch_strategy="strict")
    backend.adapters[1].status = "Disconnected"
    backend.adapters[1].ipv4 = None
    ctrl.refresh_adapters()
    with suppress(RuntimeError, ValueError):
        ctrl.set_mode("wifi")
    assert backend.adapters[0].is_up, "The only working connection was turned off"
    assert ctrl.current_mode != "wifi"


def test_never_disable_selected_primary_if_both_choices_are_identical(make_controller):
    ctrl, backend = make_controller(switch_strategy="strict")
    with suppress(RuntimeError, ValueError):
        ctrl.set_selected_adapters("Ethernet", "Ethernet")
        ctrl.set_mode("ethernet")
    assert backend.adapters[0].is_up, "The selected primary was also disabled as the backup"


def test_wifi_only_device_is_not_assigned_to_ethernet(make_controller):
    backend = MockNetworkBackend()
    backend.adapters.pop(0)
    ctrl, _ = make_controller(backend=backend)
    assert ctrl.get_adapter("ethernet") is None
    assert ctrl.get_adapter("wifi").name == "Wi-Fi"


def test_strict_and_failover_must_not_silently_conflict(make_controller):
    ctrl, _ = make_controller(switch_strategy="strict", auto_failover=True, failover_threshold=3)
    try:
        ctrl.set_mode("ethernet")
    except (RuntimeError, ValueError):
        return  # Explicitly rejecting incompatible settings is acceptable.
    if not ctrl.config.auto_failover:
        return  # The UI should also explain the automatic change.
    ctrl.monitor._probe_fn = lambda ip: (
        (False, None, "timeout") if ip == "10.0.0.1" else (True, 11.0, "")
    )
    for _ in range(5):
        ctrl.monitor.check_once()
    assert ctrl.current_mode == "wifi", "Failover was enabled but could not reach the backup"


def test_combined_start_failure_rolls_back_metrics(make_controller):
    # Only occupy our own temporary localhost port.
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        ctrl, backend = make_controller(http_proxy_port=occupied.getsockname()[1])
        before = network_state(backend)
        with suppress(OSError, RuntimeError):
            ctrl.set_mode("combined")
        if ctrl.current_mode == "combined" and ctrl.proxy.is_running:
            return  # A future implementation might select another free port.
        assert network_state(backend) == before, "Failed startup changed adapter priorities"
        assert not ctrl.proxy.is_running


def test_retry_failed_system_proxy_restore(make_controller, monkeypatch):
    ctrl, backend = make_controller(apply_system_proxy=True)
    original = backend.get_system_proxy()
    ctrl.set_mode("combined")

    def fail(*args, **kwargs):
        raise OSError("Simulated temporary restore failure")

    with monkeypatch.context() as m:
        m.setattr(backend, "set_system_proxy", fail)
        with suppress(OSError, RuntimeError):
            ctrl.set_mode("default")
    ctrl.set_mode("default")
    assert backend.get_system_proxy() == original, "The proxy backup was lost on the first error"


def test_reset_after_interrupted_session_restores_previous_proxy(make_controller):
    old, backend = make_controller(apply_system_proxy=True)
    backend.proxy_state = {"enabled": True, "server": "previous.invalid:8080", "override": "<local>"}
    original = backend.get_system_proxy()
    old.set_mode("combined")
    old.proxy.stop()  # Simulate loss of the listener without running controller cleanup.
    fresh, _ = make_controller(backend=backend, apply_system_proxy=True)
    fresh.set_mode("default")
    assert backend.get_system_proxy() == original, "Windows would still point at the stopped local proxy"


def test_closing_desktop_app_undoes_strict_mode(make_controller):
    ctrl, backend = make_controller(switch_strategy="strict")
    before = network_state(backend)
    ctrl.set_mode("ethernet")
    ctrl.shutdown()
    assert network_state(backend) == before, "Closing left a disabled adapter or manual priority"


def test_reconnect_starts_new_measurement_window(make_controller):
    ctrl, backend = make_controller()
    wifi = backend.adapters[1]
    wifi.status, wifi.ipv4 = "Disconnected", None
    ctrl.refresh_adapters()
    for _ in range(10):
        ctrl.monitor.check_once()
    wifi.status, wifi.ipv4 = "Up", "10.0.0.3"
    ctrl.refresh_adapters()
    result = ctrl.monitor.check_once()["wifi"]
    assert result.online
    assert result.loss_pct == 0, "Old disconnected samples are being counted against a fresh link"


def test_stop_with_open_local_tunnel_finishes_cleanup():
    proxy = MultiLinkProxyServer(http_port=0, socks_port=0, ethernet_pin_port=0, wifi_pin_port=0)
    proxy.update_links({"ethernet": LinkEndpoint("ethernet", "Mock Ethernet", "127.0.0.1")})
    proxy.start()
    try:
        with socket.socket() as target:
            target.settimeout(3)
            target.bind(("127.0.0.1", 0))
            target.listen()
            address = "127.0.0.1:%d" % target.getsockname()[1]
            with socket.create_connection(("127.0.0.1", proxy.bound_http_port), timeout=3) as client:
                client.sendall(f"CONNECT {address} HTTP/1.1\r\nHost: {address}\r\n\r\n".encode())
                peer, _ = target.accept()
                with peer:
                    peer.settimeout(3)
                    assert b"200" in client.recv(512)
                    client.sendall(b"x")
                    assert peer.recv(1) == b"x"
                    proxy.stop(timeout=1.0)
                    assert proxy.get_stats()["ethernet"].active_connections == 0, "Pending tunnel after stop"
    finally:
        proxy.stop()
