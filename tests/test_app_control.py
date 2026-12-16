"""Unit and integration tests for App Data Manager and Focus Whitelist."""

from __future__ import annotations

from pathlib import Path

import pytest

from net_switcher.adapters import MockNetworkBackend
from net_switcher.app_control import MockAppControlBackend, is_protected_app
from net_switcher.config import AppConfig
from net_switcher.controller import MODE_DEFAULT, NetSwitcherController


def _make_controller(tmp_path: Path):
    backend = MockNetworkBackend()
    app_backend = MockAppControlBackend()
    cfg = AppConfig(
        http_proxy_port=0,
        socks_proxy_port=0,
        ethernet_pin_port=0,
        wifi_pin_port=0,
    )
    cfg.save = lambda path=tmp_path / "cfg.json": AppConfig.save(cfg, path)  # type: ignore[method-assign]
    ctrl = NetSwitcherController(
        backend=backend,
        config=cfg,
        demo_mode=True,
        app_backend=app_backend,
    )
    ctrl.refresh_adapters()
    return ctrl, app_backend


def test_protected_system_apps_cannot_be_paused(tmp_path: Path):
    assert is_protected_app(r"C:\Windows\System32\svchost.exe") is True
    assert is_protected_app(r"C:\Apps\NetSwitcher.exe") is True
    assert is_protected_app(r"C:\Program Files\Google\Chrome\Application\chrome.exe") is False

    ctrl, _ab = _make_controller(tmp_path)
    try:
        with pytest.raises(ValueError, match="protected"):
            ctrl.set_app_paused(r"C:\Windows\System32\svchost.exe", True)
    finally:
        ctrl.shutdown()


def test_pause_resume_and_restore_all_apps(tmp_path: Path):
    ctrl, ab = _make_controller(tmp_path)
    try:
        apps = ctrl.refresh_apps()
        chrome = next(a for a in apps if a.name.lower() == "chrome.exe")
        assert chrome.paused is False

        apps = ctrl.set_app_paused(chrome.exe_path, True)
        chrome_after = next(a for a in apps if a.name.lower() == "chrome.exe")
        assert chrome_after.paused is True
        assert chrome_after.connections == 0

        apps = ctrl.set_app_paused(chrome.exe_path, False)
        chrome_resumed = next(a for a in apps if a.name.lower() == "chrome.exe")
        assert chrome_resumed.paused is False

        # Pause two apps and verify restore_all_apps clears everything
        steam = next(a for a in apps if a.name.lower() == "steam.exe")
        ctrl.set_app_paused(chrome.exe_path, True)
        ctrl.set_app_paused(steam.exe_path, True)
        assert len(ab.list_paused_programs()) == 2

        apps = ctrl.restore_all_apps()
        assert len(ab.list_paused_programs()) == 0
        assert all(not a.paused for a in apps)
    finally:
        ctrl.shutdown()


def test_focus_mode_pauses_non_whitelisted_and_resumes_on_whitelist(tmp_path: Path):
    ctrl, ab = _make_controller(tmp_path)
    try:
        apps = ctrl.refresh_apps()
        game = next(a for a in apps if a.name.lower() == "valorant.exe")
        discord = next(a for a in apps if a.name.lower() == "discord.exe")

        # Whitelist Valorant before turning on Focus Mode
        ctrl.toggle_app_whitelist(game.exe_path, True)
        apps = ctrl.set_focus_mode(True)
        assert ctrl.app_control.focus_mode is True

        by_name = {a.name.lower(): a for a in apps}
        assert by_name["valorant.exe"].whitelisted is True
        assert by_name["valorant.exe"].paused is False
        assert by_name["chrome.exe"].paused is True
        assert by_name["steam.exe"].paused is True
        assert by_name["discord.exe"].paused is True

        # Adding Discord to whitelist while Focus Mode is active automatically unpauses Discord
        apps = ctrl.toggle_app_whitelist(discord.exe_path, True)
        by_name = {a.name.lower(): a for a in apps}
        assert by_name["discord.exe"].whitelisted is True
        assert by_name["discord.exe"].paused is False
        assert by_name["chrome.exe"].paused is True

        # Turning Focus Mode off restores all paused apps
        apps = ctrl.set_focus_mode(False)
        assert ctrl.app_control.focus_mode is False
        assert len(ab.list_paused_programs()) == 0
        assert all(not a.paused for a in apps)
    finally:
        ctrl.shutdown()


def test_emergency_restore_and_shutdown_unblock_paused_apps(tmp_path: Path):
    ctrl, ab = _make_controller(tmp_path)
    apps = ctrl.refresh_apps()
    chrome = next(a for a in apps if a.name.lower() == "chrome.exe")

    ctrl.set_app_paused(chrome.exe_path, True)
    assert len(ab.list_paused_programs()) == 1

    ctrl.set_mode(MODE_DEFAULT)
    assert len(ab.list_paused_programs()) == 0

    ctrl.set_app_paused(chrome.exe_path, True)
    assert len(ab.list_paused_programs()) == 1
    ctrl.shutdown()
    assert len(ab.list_paused_programs()) == 0


def test_app_whitelist_config_roundtrip(tmp_path: Path):
    cfg_path = tmp_path / "cfg.json"
    cfg = AppConfig(app_whitelist=[r"C:\Games\Valorant.exe", r"C:\Apps\Discord.exe"])
    cfg.save(cfg_path)
    loaded = AppConfig.load(cfg_path)
    assert loaded.app_whitelist == [r"C:\Games\Valorant.exe", r"C:\Apps\Discord.exe"]
