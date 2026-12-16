"""Entry point for NetSwitcher (GUI and CLI)."""

from __future__ import annotations

import argparse
import signal
import sys
import time

from net_switcher.adapters import MockNetworkBackend, WindowsNetworkBackend
from net_switcher.controller import NetSwitcherController
from net_switcher.config import AppConfig
from net_switcher.desktop import claim_instance, focus_existing_window, release_instance


def run_cli(args: argparse.Namespace, controller: NetSwitcherController) -> int:
    controller.refresh_adapters()

    if args.command == "status":
        print(f"Privileges: {'Admin/Demo' if controller.has_privileges() else 'Standard User (not elevated)'}")
        print(f"Selected Ethernet: {controller.config.ethernet_adapter or '(none)'}")
        print(f"Selected Wi-Fi:    {controller.config.wifi_adapter or '(none)'}")
        print("\nDiscovered Adapters:")
        for a in controller.adapters:
            auto = "auto" if a.auto_metric else "manual"
            print(
                f"  [{a.if_index:>2}] {a.name:<18} kind={a.kind:<8} status={a.status:<12} "
                f"ip={str(a.ipv4 or '-'):<15} metric={str(a.metric)}({auto})"
            )
        return 0

    if args.command == "mode":
        if args.strategy:
            controller.update_settings(switch_strategy=args.strategy)
        if args.policy:
            controller.update_settings(balance_policy=args.policy)
        if args.weight is not None:
            controller.update_settings(ethernet_weight=args.weight)
        if args.system_proxy:
            controller.update_settings(apply_system_proxy=True)

        if args.target == "default":
            controller.set_mode("default")
            return 0
        try:
            controller.start_background_services()
            controller.monitor.check_once()
            controller.set_mode(args.target)
            print("Monitoring active. Press Ctrl+C to restore previous settings.")
            stop = False

            def _handle_sig(_sig, _frame):
                nonlocal stop
                stop = True

            signal.signal(signal.SIGINT, _handle_sig)
            while not stop:
                time.sleep(0.5)
        finally:
            controller.shutdown()
        return 0

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="net-switcher",
        description="Windows Ethernet / Wi-Fi Switcher + Local Load-Balancing Proxy",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run with simulated Ethernet/Wi-Fi adapters (safe for testing without Admin).",
    )
    parser.add_argument("--startup", action="store_true", help="Open in tray without applying a mode.")
    parser.add_argument("--handoff", action="store_true", help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("status", help="List discovered network adapters and current selection.")

    mode_p = sub.add_parser("mode", help="Switch network mode from the command line.")
    mode_p.add_argument("target", choices=["ethernet", "wifi", "combined", "gaming", "default"])
    mode_p.add_argument("--strategy", choices=["metric", "strict"], default=None)
    mode_p.add_argument("--policy", choices=["sticky_host", "weighted", "round_robin", "adaptive"], default=None)
    mode_p.add_argument("--weight", type=int, default=None, help="Ethernet weight 0..100 for combined mode")
    mode_p.add_argument(
        "--system-proxy",
        action="store_true",
        help="Apply Windows System HTTP proxy when running combined mode.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.demo and args.command != "status" and not claim_instance(args.handoff):
        if not args.startup and sys.platform == "win32":
            if not focus_existing_window():
                import ctypes
                ctypes.windll.user32.MessageBoxW(
                    None,
                    "NetSwitcher is already running in the background.\n\n"
                    "Click the ^ arrow near your Windows clock (system tray) to open or quit it, "
                    "or end NetSwitcher.exe in Task Manager.",
                    "NetSwitcher 2",
                    64,
                )
        return 1
    try:
        backend = MockNetworkBackend() if args.demo else WindowsNetworkBackend()
        cfg = None
        if args.demo:
            cfg = AppConfig(http_proxy_port=0, socks_proxy_port=0, ethernet_pin_port=0, wifi_pin_port=0)
            cfg.save = lambda: None
        controller = NetSwitcherController(
            backend=backend,
            config=cfg,
            demo_mode=args.demo,
            on_log=print if args.command else None,
        )

        if args.command:
            return run_cli(args, controller)

        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NetSwitcher.App.1")
            except Exception:
                pass

        from net_switcher.gui import NetSwitcherApp

        app = NetSwitcherApp(controller, startup=args.startup)
        app.mainloop()
        return 0
    finally:
        release_instance()


if __name__ == "__main__":
    sys.exit(main())
