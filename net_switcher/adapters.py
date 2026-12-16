"""Windows network adapter discovery, routing control, and system proxy helpers."""

from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows fallback
    winreg = None  # type: ignore[assignment]


@dataclass
class AdapterInfo:
    name: str
    description: str
    if_index: int
    status: str  # "Up", "Disconnected", "Disabled", etc.
    kind: str  # "ethernet", "wifi", "other"
    ipv4: Optional[str] = None
    gateway: Optional[str] = None
    metric: Optional[int] = None
    auto_metric: bool = True
    link_speed: str = ""
    guid: str = ""

    @property
    def is_up(self) -> bool:
        return self.status.lower() == "up" and bool(self.ipv4)

    @property
    def label(self) -> str:
        ip_part = self.ipv4 or self.status
        return f"{self.name} ({ip_part})"


def is_admin() -> bool:
    """Return True if the current process has Windows Administrator privileges."""
    if os.name != "nt":
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin(extra_args: Optional[List[str]] = None) -> bool:
    """Prompt UAC and relaunch the current process elevated."""
    if os.name != "nt":
        return False
    args = list(sys.argv[1:]) if getattr(sys, "frozen", False) else list(sys.argv)
    args = [arg for arg in args if arg not in ("--startup", "--handoff")]
    if extra_args:
        args.extend(extra_args)
    params = subprocess.list2cmdline(args)
    ctypes.windll.shell32.ShellExecuteW.restype = ctypes.c_void_p
    result = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, params, None, 1
    )
    return int(result or 0) > 32


def classify_adapter(name: str, description: str, media_type: str = "") -> str:
    """Classify an adapter as 'wifi', 'ethernet', or 'other'."""
    blob = f"{name} {description} {media_type}".lower()
    wifi_patterns = (
        r"\bwi-?fi\b",
        r"\bwireless\b",
        r"802\.11",
        r"\bwlan\b",
        r"\blte\b",
        r"\bcellular\b",
        r"\bwwan\b",
    )
    virtual_tokens = (
        "loopback",
        "virtual",
        "vethernet",
        "hyper-v",
        "vmware",
        "virtualbox",
        "tailscale",
        "wireguard",
        "wintun",
        "zerotier",
        "openvpn",
        "tap-windows",
        "bluetooth",
        "nordlynx",
    )
    if any(tok in blob for tok in virtual_tokens):
        return "other"
    if any(re.search(pat, blob) for pat in wifi_patterns):
        return "wifi"
    if "ethernet" in blob or "802.3" in blob or "gigabit" in blob or "realtek pcie" in blob or re.search(r"\blan\b", name.lower()):
        return "ethernet"
    return "other"


class NetworkBackend(ABC):
    """Abstract interface for inspecting and controlling OS network adapters."""

    @abstractmethod
    def list_adapters(self) -> List[AdapterInfo]:
        """Return all discovered network adapters."""

    @abstractmethod
    def set_interface_metric(self, if_index: int, metric: int) -> None:
        """Disable AutomaticMetric and assign a manual IPv4 interface metric."""

    @abstractmethod
    def reset_interface_metric(self, if_index: int) -> None:
        """Restore AutomaticMetric on the given IPv4 interface."""

    @abstractmethod
    def set_adapter_enabled(self, name: str, enabled: bool) -> None:
        """Enable or disable a Windows network adapter by name."""

    @abstractmethod
    def get_system_proxy(self) -> Dict[str, object]:
        """Read current OS HTTP proxy state."""

    @abstractmethod
    def set_system_proxy(
        self,
        enabled: bool,
        server: str = "",
        override: str = "<local>;localhost;127.0.0.1",
    ) -> None:
        """Configure OS HTTP proxy state."""


class WindowsNetworkBackend(NetworkBackend):
    """Real Windows backend powered by PowerShell NetTCPIP/NetAdapter cmdlets + winreg."""

    _INTERNET_SETTINGS_KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"

    def _run_ps(self, script: str, env_vars: Optional[Dict[str, str]] = None, timeout: float = 15.0) -> str:
        env = os.environ.copy()
        if env_vars:
            env.update(env_vars)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            timeout=timeout,
            env=env,
            creationflags=creationflags,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "PowerShell command failed").strip()
            raise RuntimeError(err)
        return proc.stdout.strip()

    def list_adapters(self) -> List[AdapterInfo]:
        script = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$adapters = Get-NetAdapter | Where-Object { $_.HardwareInterface -eq $true -or $_.Status -eq 'Up' }
$ips = Get-NetIPAddress -AddressFamily IPv4
$ifaces = Get-NetIPInterface -AddressFamily IPv4
$routes = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue

$result = foreach ($a in $adapters) {
    $idx = $a.ifIndex
    $ipObj = $ips | Where-Object { $_.InterfaceIndex -eq $idx -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1' } | Select-Object -First 1
    $ifaceObj = $ifaces | Where-Object { $_.InterfaceIndex -eq $idx } | Select-Object -First 1
    $routeObj = $routes | Where-Object { $_.InterfaceIndex -eq $idx } | Sort-Object RouteMetric | Select-Object -First 1
    [PSCustomObject]@{
        guid        = [string]$a.InterfaceGuid
        name        = $a.Name
        description = $a.InterfaceDescription
        ifIndex     = [int]$idx
        status      = [string]$a.Status
        mediaType   = [string]$a.NdisPhysicalMedium
        linkSpeed   = [string]$a.LinkSpeed
        ipv4        = if ($ipObj) { [string]$ipObj.IPAddress } else { $null }
        gateway     = if ($routeObj) { [string]$routeObj.NextHop } else { $null }
        metric      = if ($ifaceObj) { [int]$ifaceObj.InterfaceMetric } else { $null }
        autoMetric  = if ($ifaceObj) { ([string]$ifaceObj.AutomaticMetric -eq 'Enabled') } else { $true }
    }
}
$result | ConvertTo-Json -Depth 3 -Compress
"""
        raw = self._run_ps(script)
        if not raw:
            return []
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = [parsed]

        adapters: List[AdapterInfo] = []
        for item in parsed:
            name = str(item.get("name") or "")
            desc = str(item.get("description") or "")
            media = str(item.get("mediaType") or "")
            adapters.append(
                AdapterInfo(
                    name=name,
                    guid=str(item.get("guid") or "").lower(),
                    description=desc,
                    if_index=int(item.get("ifIndex", 0)),
                    status=str(item.get("status") or "Unknown"),
                    kind=classify_adapter(name, desc, media),
                    ipv4=item.get("ipv4") or None,
                    gateway=item.get("gateway") or None,
                    metric=item.get("metric"),
                    auto_metric=bool(item.get("autoMetric", True)),
                    link_speed=str(item.get("linkSpeed") or ""),
                )
            )
        adapters.sort(key=lambda a: (0 if a.kind in ("ethernet", "wifi") else 1, 0 if a.is_up else 1, a.name.lower()))
        return adapters

    def set_interface_metric(self, if_index: int, metric: int) -> None:
        if metric < 1 or metric > 9999:
            raise ValueError("Metric must be between 1 and 9999")
        script = (
            "Set-NetIPInterface -InterfaceIndex ([int]$env:NS_IF_INDEX) "
            "-AddressFamily IPv4 -AutomaticMetric Disabled -InterfaceMetric ([int]$env:NS_METRIC) "
            "-ErrorAction Stop"
        )
        self._run_ps(script, env_vars={"NS_IF_INDEX": str(if_index), "NS_METRIC": str(metric)})

    def reset_interface_metric(self, if_index: int) -> None:
        script = (
            "Set-NetIPInterface -InterfaceIndex ([int]$env:NS_IF_INDEX) "
            "-AddressFamily IPv4 -AutomaticMetric Enabled -ErrorAction Stop"
        )
        self._run_ps(script, env_vars={"NS_IF_INDEX": str(if_index)})

    def set_adapter_enabled(self, name: str, enabled: bool) -> None:
        cmd = "Enable-NetAdapter" if enabled else "Disable-NetAdapter"
        script = ("$ErrorActionPreference='Stop'; $nic = @(Get-NetAdapter | Where-Object Name -eq $env:NS_ADAPTER); "
                  "if ($nic.Count -ne 1) { throw 'Adapter missing or ambiguous' }; "
                  f"$nic[0] | {cmd} -Confirm:$false -ErrorAction Stop")
        self._run_ps(script, env_vars={"NS_ADAPTER": name})

    def get_system_proxy(self) -> Dict[str, object]:
        if winreg is None:
            return {"enabled": False, "server": "", "override": ""}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._INTERNET_SETTINGS_KEY, 0, winreg.KEY_READ) as key:
            def _read(val_name: str, default: object) -> object:
                try:
                    val, _ = winreg.QueryValueEx(key, val_name)
                    return val
                except FileNotFoundError:
                    return default

            return {
                "enabled": bool(_read("ProxyEnable", 0)),
                "server": str(_read("ProxyServer", "")),
                "override": str(_read("ProxyOverride", "")),
            }

    def set_system_proxy(
        self,
        enabled: bool,
        server: str = "",
        override: str = "<local>;localhost;127.0.0.1",
    ) -> None:
        if winreg is None:
            raise RuntimeError("winreg is only available on Windows")
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._INTERNET_SETTINGS_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1 if enabled else 0)
            if enabled:
                winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, server)
                winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, override)
            else:
                if server is not None:
                    winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, server)
                if override is not None:
                    winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, override)

        # Notify WinINET so browsers and system apps pick up the change immediately.
        try:
            wininet = ctypes.windll.wininet
            wininet.InternetSetOptionW(0, 39, 0, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
            wininet.InternetSetOptionW(0, 37, 0, 0)  # INTERNET_OPTION_REFRESH
        except Exception:
            pass


@dataclass
class MockNetworkBackend(NetworkBackend):
    """In-memory fake network backend for tests and safe --demo mode."""

    adapters: List[AdapterInfo] = field(
        default_factory=lambda: [
            AdapterInfo(
                name="Ethernet",
                description="Realtek PCIe GbE Family Controller (Demo)",
                if_index=10,
                status="Up",
                kind="ethernet",
                ipv4="127.0.0.1",
                gateway="192.168.1.1",
                metric=25,
                auto_metric=True,
                link_speed="1 Gbps",
            ),
            AdapterInfo(
                name="Wi-Fi",
                description="Intel Wi-Fi 6 / LTE Hotspot (Demo)",
                if_index=11,
                status="Up",
                kind="wifi",
                ipv4="127.0.0.1",
                gateway="192.168.43.1",
                metric=35,
                auto_metric=True,
                link_speed="300 Mbps",
            ),
        ]
    )
    proxy_state: Dict[str, object] = field(
        default_factory=lambda: {"enabled": False, "server": "", "override": ""}
    )
    history: List[str] = field(default_factory=list)

    def list_adapters(self) -> List[AdapterInfo]:
        return [AdapterInfo(**a.__dict__) for a in self.adapters]

    def set_interface_metric(self, if_index: int, metric: int) -> None:
        for adapter in self.adapters:
            if adapter.if_index == if_index:
                adapter.metric = metric
                adapter.auto_metric = False
                self.history.append(f"metric:{if_index}={metric}")
                return
        raise ValueError(f"Unknown interface index: {if_index}")

    def reset_interface_metric(self, if_index: int) -> None:
        for adapter in self.adapters:
            if adapter.if_index == if_index:
                adapter.metric = 25 if adapter.kind == "ethernet" else 35
                adapter.auto_metric = True
                self.history.append(f"reset_metric:{if_index}")
                return
        raise ValueError(f"Unknown interface index: {if_index}")

    def set_adapter_enabled(self, name: str, enabled: bool) -> None:
        for adapter in self.adapters:
            if adapter.name == name:
                adapter.status = "Up" if enabled else "Disabled"
                if not enabled:
                    adapter.ipv4 = None
                elif not adapter.ipv4:
                    adapter.ipv4 = "127.0.0.1"
                self.history.append(f"enabled:{name}={enabled}")
                return
        raise ValueError(f"Unknown adapter: {name}")

    def get_system_proxy(self) -> Dict[str, object]:
        return dict(self.proxy_state)

    def set_system_proxy(
        self,
        enabled: bool,
        server: str = "",
        override: str = "<local>;localhost;127.0.0.1",
    ) -> None:
        self.proxy_state = {"enabled": enabled, "server": server, "override": override}
        self.history.append(f"sys_proxy:{enabled}:{server}")
