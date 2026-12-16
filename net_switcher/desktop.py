"""Opt-in Windows startup, instance ownership and notification-area actions."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
import subprocess
import sys
import time
import threading

HOLDER = None
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def other_instance():
    # Legacy builds have no mutex. Their exact window title is different from v2.
    return os.name == "nt" and bool(ctypes.windll.user32.FindWindowW(None, "NetSwitcher"))


def focus_existing_window() -> bool:
    """Bring an existing NetSwitcher 2 window to the foreground if one exists."""
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, "NetSwitcher 2")
        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            return True
    except Exception:
        pass
    return False


def release_instance() -> None:
    """Explicitly release the single-instance mutex handle on clean exit."""
    global HOLDER
    if os.name != "nt" or not HOLDER:
        return
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle(HOLDER)
    except Exception:
        pass
    finally:
        HOLDER = None


def claim_instance(wait=False):
    global HOLDER
    if os.name != "nt" or HOLDER:
        return True
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    # Brief grace window (2.5s) handles quick close-and-relaunch while previous instance finishes cleanup.
    deadline = time.monotonic() + (10.0 if wait else 2.5)
    while True:
        handle = kernel.CreateMutexW(None, False, "Local\\NetSwitcher.Desktop.v2")
        if not handle:
            return False
        if ctypes.get_last_error() != 183:
            HOLDER = handle
            return True
        kernel.CloseHandle(handle)
        if time.monotonic() >= deadline:
            return False
        time.sleep(.2)


def startup_enabled():
    if os.name != "nt":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, "NetSwitcher")[0])
    except OSError:
        return False


def set_startup(enable):
    import winreg
    argv = [sys.executable]
    if not getattr(sys, "frozen", False):
        interpreter = Path(sys.executable).with_name("pythonw.exe")
        argv = [str(interpreter) if interpreter.exists() else sys.executable,
                str(Path(__file__).resolve().parents[1] / "main.py")]
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enable:
            winreg.SetValueEx(key, "NetSwitcher", 0, winreg.REG_SZ, subprocess.list2cmdline(argv + ["--startup"]))
        elif startup_enabled():
            winreg.DeleteValue(key, "NetSwitcher")


def tray_icon(emit):
    import pystray
    from PIL import Image
    path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "assets" / "logo.png"
    def send(action):
        def callback(icon, item):
            emit(action)
        return callback
    item = pystray.MenuItem
    icon = pystray.Icon("NetSwitcher", Image.open(path).copy(), "NetSwitcher 2", pystray.Menu(
        item("Open NetSwitcher", send("show"), default=True),
        pystray.Menu.SEPARATOR,
        item("Gaming Stability", send("gaming")),
        item("Prefer Ethernet", send("ethernet")),
        item("Prefer Wi-Fi", send("wifi")),
        item("Combined Links", send("combined")),
        pystray.Menu.SEPARATOR,
        item("Emergency restore", send("default")),
        item("Restore and quit", send("quit")),
    ))
    ready = threading.Event()
    def show(instance):
        instance.visible = True
        ready.set()
    icon.run_detached(setup=show)
    if not ready.wait(2):
        icon.stop()
        raise RuntimeError("Windows could not create the tray icon. The window will stay open.")
    return icon
