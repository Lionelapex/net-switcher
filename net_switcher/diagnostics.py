"""User-initiated checks. No routing or proxy changes."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import ipaddress
import socket
import subprocess

from .config import LINKS
from .monitor import probe_tcp_from_ip


def gateway_status(address):
    if not address:
        return "No default router"
    try:
        ip = str(ipaddress.IPv4Address(address))
        ping = subprocess.run(["ping.exe", "-4", "-n", "1", "-w", "1000", ip],
                              capture_output=True, timeout=3, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if ping.returncode == 0 and b"TTL=" in ping.stdout.upper():
            return "Responded"
        return "No reply (some routers ignore ping)"
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return "Unable to check"


def dns_status():
    try:
        socket.getaddrinfo("www.microsoft.com", 443, socket.AF_INET, socket.SOCK_STREAM)
        return "Windows resolved www.microsoft.com."
    except OSError:
        return "Windows DNS lookup failed. Check DNS settings or sign in to the network."


def diagnose(ctrl):
    ctrl.refresh_adapters()
    demo = ctrl.demo_mode
    def check(key):
        a = ctrl.get_adapter(key)
        label = "Ethernet" if key == "ethernet" else "Wi-Fi"
        if not a or not a.is_up:
            return label + "     No active IPv4 connection. Check the adapter and connection."
        router = "Responded" if demo else gateway_status(a.gateway)
        ok, ms, err = ctrl.monitor._probe_fn(a.ipv4) if demo else probe_tcp_from_ip(a.ipv4)
        internet = f"Reachable in {ms:.0f} ms" if ok else f"TCP check failed. {err}"
        return f"{label}   /   {a.name}\nRouter    {router}\nInternet  {internet}"
    with ThreadPoolExecutor(max_workers=3) as pool:
        dns = pool.submit(dns_status) if not demo else None
        blocks = list(pool.map(check, LINKS))
        blocks.append("DNS   " + (dns.result() if dns else "Simulated lookup passed."))
    proxy = ctrl.backend.get_system_proxy()
    local = f"127.0.0.1:{ctrl.proxy.bound_http_port}"
    status = "Off"
    if proxy["enabled"]:
        if proxy["server"] == local:
            status = "NetSwitcher is serving Windows." if ctrl.proxy.is_running else "Local address in use. Check the other instance or use recovery."
        else:
            status = "External Windows proxy configured."
    blocks.append("Windows proxy   " + status)
    return "\n\n".join(blocks)
