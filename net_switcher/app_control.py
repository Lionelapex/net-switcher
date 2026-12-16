"""Per-application internet monitor, pause/resume firewall control, and Focus Whitelist."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

FIREWALL_GROUP = "NetSwitcher App Control"

PROTECTED_EXES: Set[str] = {
    "system",
    "idle",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "winlogon.exe",
    "svchost.exe",
    "dwm.exe",
    "explorer.exe",
    "taskhostw.exe",
    "sihost.exe",
    "ctfmon.exe",
    "conhost.exe",
    "spoolsv.exe",
    "msmpeng.exe",
    "netswitcher.exe",
    "netswitcher-2.exe",
    "powershell.exe",
    "pwsh.exe",
    "cmd.exe",
}


def normalize_app_key(path_or_name: str) -> str:
    """Normalize an executable path or name to a stable lowercase lookup key."""
    return os.path.normpath(path_or_name.strip()).casefold()


def app_basename(path_or_name: str) -> str:
    return os.path.basename(path_or_name.strip()).casefold()


def is_protected_app(path_or_name: str) -> bool:
    """Return True if blocking this executable could disrupt Windows or NetSwitcher itself."""
    base = app_basename(path_or_name)
    if not base or base in PROTECTED_EXES:
        return True
    try:
        self_exe = os.path.normpath(sys.executable).casefold()
        if normalize_app_key(path_or_name) == self_exe:
            return True
    except Exception:
        pass
    lower_path = path_or_name.replace("/", "\\").casefold()
    if "\\windows\\system32\\" in lower_path and base in PROTECTED_EXES:
        return True
    return False


def rule_prefix_for_program(exe_path: str) -> str:
    """Deterministic, safe Windows Firewall DisplayName prefix for an executable."""
    norm = normalize_app_key(exe_path)
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:10]
    base = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in app_basename(exe_path))[:32]
    return f"NetSwitcher-Pause-{base}-{digest}"


@dataclass
class AppNetworkUsage:
    name: str  # e.g. "chrome.exe"
    exe_path: str  # Full path to .exe
    connections: int = 0
    pids: List[int] = field(default_factory=list)
    io_bytes_total: int = 0
    rate_kbps: float = 0.0
    paused: bool = False
    whitelisted: bool = False
    protected: bool = False

    @property
    def display_name(self) -> str:
        stem = Path(self.name).stem
        if stem.islower() and len(stem) <= 18:
            return stem.capitalize()
        return stem or self.name


class AppControlBackend(ABC):
    """Abstract OS backend for scanning network-active apps and pausing them via firewall."""

    @abstractmethod
    def scan_active_apps(self) -> List[AppNetworkUsage]:
        """Return currently running apps with active network connections or existing pause rules."""

    @abstractmethod
    def list_paused_programs(self) -> Set[str]:
        """Return normalized executable paths currently blocked in NetSwitcher's firewall group."""

    @abstractmethod
    def pause_program(self, exe_path: str) -> None:
        """Block outbound and inbound internet traffic for exe_path."""

    @abstractmethod
    def resume_program(self, exe_path: str) -> None:
        """Remove NetSwitcher's block rules for exe_path."""

    @abstractmethod
    def restore_all_programs(self) -> None:
        """Remove every firewall rule in NetSwitcher's app control group."""


class WindowsAppControlBackend(AppControlBackend):
    """Native Windows implementation using NetTCPIP + NetSecurity (Windows Defender Firewall)."""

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
            text=True,
            timeout=timeout,
            env=env,
            creationflags=creationflags,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "PowerShell command failed").strip()
            raise RuntimeError(err)
        return proc.stdout.strip()

    def list_paused_programs(self) -> Set[str]:
        script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$rules = Get-NetFirewallRule -Group $env:NS_FW_GROUP
if (-not $rules) { '[]'; exit 0 }
$apps = foreach ($r in $rules) {
    $af = $r | Get-NetFirewallApplicationFilter
    if ($af -and $af.Program) { [string]$af.Program }
}
@($apps | Sort-Object -Unique) | ConvertTo-Json -Compress
"""
        raw = self._run_ps(script, env_vars={"NS_FW_GROUP": FIREWALL_GROUP})
        if not raw:
            return set()
        parsed = json.loads(raw)
        if isinstance(parsed, str):
            parsed = [parsed]
        return {normalize_app_key(p) for p in parsed if p}

    def scan_active_apps(self) -> List[AppNetworkUsage]:
        script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$tcp = Get-NetTCPConnection | Where-Object {
    $_.OwningProcess -gt 4 -and
    $_.State -in @('Established', 'SynSent', 'SynReceived', 'CloseWait', 'FinWait1', 'FinWait2') -and
    $_.RemoteAddress -notin @('127.0.0.1', '::1', '0.0.0.0', '::')
}
$udp = Get-NetUDPEndpoint | Where-Object { $_.OwningProcess -gt 4 }
$connCounts = @{}
foreach ($c in $tcp) {
    $pidKey = [int]$c.OwningProcess
    $connCounts[$pidKey] = ($connCounts[$pidKey] -as [int]) + 1
}
foreach ($u in $udp) {
    $pidKey = [int]$u.OwningProcess
    if (-not $connCounts.ContainsKey($pidKey)) {
        $connCounts[$pidKey] = 1
    }
}
$byPath = @{}
$procs = Get-Process | Where-Object { $_.Id -gt 4 }
foreach ($p in $procs) {
    $pidVal = [int]$p.Id
    $cnt = if ($connCounts.ContainsKey($pidVal)) { [int]$connCounts[$pidVal] } else { 0 }
    if ($cnt -le 0) { continue }
    $path = $p.Path
    if (-not $path) { continue }
    $key = $path.ToLowerInvariant()
    if (-not $byPath.ContainsKey($key)) {
        $byPath[$key] = @{
            name = [IO.Path]::GetFileName($path)
            exePath = [string]$path
            connections = 0
            pids = [System.Collections.ArrayList]@()
            ioBytes = [int64]0
        }
    }
    $entry = $byPath[$key]
    $entry.connections += $cnt
    [void]$entry.pids.Add($pidVal)
}
# Enrich with process I/O bytes via CIM for activity estimation
$cimProcs = Get-CimInstance Win32_Process -Property ProcessId, ReadTransferCount, WriteTransferCount
$ioMap = @{}
foreach ($cp in $cimProcs) {
    $ioMap[[int]$cp.ProcessId] = ([int64]$cp.ReadTransferCount + [int64]$cp.WriteTransferCount)
}
$result = foreach ($entry in $byPath.Values) {
    $totalIo = [int64]0
    foreach ($pidVal in $entry.pids) {
        if ($ioMap.ContainsKey($pidVal)) { $totalIo += $ioMap[$pidVal] }
    }
    [PSCustomObject]@{
        name = $entry.name
        exePath = $entry.exePath
        connections = [int]$entry.connections
        pids = @($entry.pids)
        ioBytes = $totalIo
    }
}
@($result) | ConvertTo-Json -Depth 3 -Compress
"""
        raw = self._run_ps(script)
        if not raw:
            return []
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = [parsed]
        apps: List[AppNetworkUsage] = []
        for item in parsed:
            exe_path = str(item.get("exePath") or "").strip()
            if not exe_path:
                continue
            name = str(item.get("name") or os.path.basename(exe_path))
            pids = item.get("pids") or []
            if isinstance(pids, int):
                pids = [pids]
            apps.append(
                AppNetworkUsage(
                    name=name,
                    exe_path=exe_path,
                    connections=int(item.get("connections") or 0),
                    pids=[int(p) for p in pids],
                    io_bytes_total=int(item.get("ioBytes") or 0),
                    protected=is_protected_app(exe_path),
                )
            )
        return apps

    def pause_program(self, exe_path: str) -> None:
        if is_protected_app(exe_path):
            raise ValueError(f"'{os.path.basename(exe_path)}' is a protected Windows or NetSwitcher app and cannot be paused.")
        prefix = rule_prefix_for_program(exe_path)
        script = r"""
$ErrorActionPreference = 'Stop'
$prog = $env:NS_PROG
$grp = $env:NS_FW_GROUP
$outName = "$($env:NS_PREFIX)-Out"
$inName = "$($env:NS_PREFIX)-In"
Get-NetFirewallRule -Group $grp -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -in @($outName, $inName) } | Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName $outName -Group $grp -Direction Outbound -Action Block -Program $prog -Profile Any -Enabled True | Out-Null
New-NetFirewallRule -DisplayName $inName -Group $grp -Direction Inbound -Action Block -Program $prog -Profile Any -Enabled True | Out-Null
"""
        self._run_ps(
            script,
            env_vars={
                "NS_PROG": os.path.normpath(exe_path),
                "NS_FW_GROUP": FIREWALL_GROUP,
                "NS_PREFIX": prefix,
            },
        )

    def resume_program(self, exe_path: str) -> None:
        prefix = rule_prefix_for_program(exe_path)
        script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$grp = $env:NS_FW_GROUP
$prog = $env:NS_PROG.ToLowerInvariant()
$outName = "$($env:NS_PREFIX)-Out"
$inName = "$($env:NS_PREFIX)-In"
$rules = Get-NetFirewallRule -Group $grp
foreach ($r in $rules) {
    $af = $r | Get-NetFirewallApplicationFilter
    if ($r.DisplayName -in @($outName, $inName) -or ($af -and $af.Program -and $af.Program.ToLowerInvariant() -eq $prog)) {
        Remove-NetFirewallRule -InputObject $r -ErrorAction SilentlyContinue
    }
}
"""
        self._run_ps(
            script,
            env_vars={
                "NS_PROG": os.path.normpath(exe_path),
                "NS_FW_GROUP": FIREWALL_GROUP,
                "NS_PREFIX": prefix,
            },
        )

    def restore_all_programs(self) -> None:
        script = r"""
$ErrorActionPreference = 'SilentlyContinue'
Get-NetFirewallRule -Group $env:NS_FW_GROUP | Remove-NetFirewallRule -ErrorAction SilentlyContinue
"""
        self._run_ps(script, env_vars={"NS_FW_GROUP": FIREWALL_GROUP})


@dataclass
class MockAppControlBackend(AppControlBackend):
    """In-memory mock app firewall backend for tests and safe --demo mode."""

    apps: List[AppNetworkUsage] = field(
        default_factory=lambda: [
            AppNetworkUsage(
                name="Valorant.exe",
                exe_path=r"C:\Riot Games\VALORANT\live\ShooterGame\Binaries\Win64\Valorant.exe",
                connections=4,
                pids=[4120],
                io_bytes_total=85_000_000,
                rate_kbps=420.0,
            ),
            AppNetworkUsage(
                name="chrome.exe",
                exe_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                connections=18,
                pids=[1820, 1894, 2110],
                io_bytes_total=310_000_000,
                rate_kbps=1450.0,
            ),
            AppNetworkUsage(
                name="steam.exe",
                exe_path=r"C:\Program Files (x86)\Steam\steam.exe",
                connections=9,
                pids=[3312],
                io_bytes_total=640_000_000,
                rate_kbps=4820.0,
            ),
            AppNetworkUsage(
                name="Discord.exe",
                exe_path=r"C:\Users\User\AppData\Local\Discord\app-1.0\Discord.exe",
                connections=5,
                pids=[2910],
                io_bytes_total=42_000_000,
                rate_kbps=180.0,
            ),
            AppNetworkUsage(
                name="OneDrive.exe",
                exe_path=r"C:\Program Files\Microsoft OneDrive\OneDrive.exe",
                connections=6,
                pids=[1550],
                io_bytes_total=220_000_000,
                rate_kbps=960.0,
            ),
            AppNetworkUsage(
                name="Spotify.exe",
                exe_path=r"C:\Users\User\AppData\Roaming\Spotify\Spotify.exe",
                connections=3,
                pids=[5100],
                io_bytes_total=58_000_000,
                rate_kbps=192.0,
            ),
        ]
    )
    paused: Set[str] = field(default_factory=set)
    history: List[str] = field(default_factory=list)

    def scan_active_apps(self) -> List[AppNetworkUsage]:
        out: List[AppNetworkUsage] = []
        for a in self.apps:
            is_paused = normalize_app_key(a.exe_path) in self.paused
            if not is_paused:
                a.io_bytes_total += int(a.rate_kbps * 1024)
            out.append(
                AppNetworkUsage(
                    name=a.name,
                    exe_path=a.exe_path,
                    connections=0 if is_paused else a.connections,
                    pids=list(a.pids),
                    io_bytes_total=a.io_bytes_total,
                    rate_kbps=0.0 if is_paused else a.rate_kbps,
                    paused=is_paused,
                    protected=is_protected_app(a.exe_path),
                )
            )
        return out

    def list_paused_programs(self) -> Set[str]:
        return set(self.paused)

    def pause_program(self, exe_path: str) -> None:
        if is_protected_app(exe_path):
            raise ValueError(f"'{os.path.basename(exe_path)}' is a protected Windows or NetSwitcher app and cannot be paused.")
        key = normalize_app_key(exe_path)
        self.paused.add(key)
        self.history.append(f"pause:{key}")

    def resume_program(self, exe_path: str) -> None:
        key = normalize_app_key(exe_path)
        self.paused.discard(key)
        self.history.append(f"resume:{key}")

    def restore_all_programs(self) -> None:
        self.paused.clear()
        self.history.append("restore_all")


class AppControlManager:
    """High-level coordinator for active app discovery, pausing, and Focus Whitelist mode."""

    def __init__(self, backend: AppControlBackend, demo_mode: bool = False) -> None:
        self.backend = backend
        self.demo_mode = demo_mode
        self._lock = threading.RLock()
        self.focus_mode: bool = False
        self._apps: List[AppNetworkUsage] = []
        self._paused_paths: Dict[str, str] = {}  # norm_key -> original exe_path
        self._prev_io: Dict[str, Tuple[int, float]] = {}

    def refresh(self, whitelist: List[str]) -> List[AppNetworkUsage]:
        wl_keys = {normalize_app_key(w) for w in whitelist if w}
        wl_names = {app_basename(w) for w in whitelist if w and os.sep not in w and "/" not in w}

        scanned = self.backend.scan_active_apps()
        paused_set = self.backend.list_paused_programs()
        now = time.monotonic()

        with self._lock:
            merged: Dict[str, AppNetworkUsage] = {}
            for app in scanned:
                key = normalize_app_key(app.exe_path)
                is_paused = key in paused_set
                is_wl = key in wl_keys or app_basename(app.exe_path) in wl_names

                rate_kbps = app.rate_kbps
                if not self.demo_mode:
                    prev = self._prev_io.get(key)
                    self._prev_io[key] = (app.io_bytes_total, now)
                    if prev is not None and not is_paused:
                        prev_bytes, prev_ts = prev
                        dt = now - prev_ts
                        if dt > 0.2 and app.io_bytes_total >= prev_bytes:
                            rate_kbps = round((app.io_bytes_total - prev_bytes) / (dt * 1024.0), 1)
                    elif is_paused:
                        rate_kbps = 0.0

                merged[key] = AppNetworkUsage(
                    name=app.name,
                    exe_path=app.exe_path,
                    connections=app.connections,
                    pids=app.pids,
                    io_bytes_total=app.io_bytes_total,
                    rate_kbps=rate_kbps,
                    paused=is_paused,
                    whitelisted=is_wl,
                    protected=app.protected or is_protected_app(app.exe_path),
                )
                if is_paused:
                    self._paused_paths[key] = app.exe_path

            # Ensure previously paused apps still appear in the list so the user can unpause them
            for key in paused_set:
                if key not in merged:
                    orig_path = self._paused_paths.get(key, key)
                    merged[key] = AppNetworkUsage(
                        name=os.path.basename(orig_path),
                        exe_path=orig_path,
                        connections=0,
                        paused=True,
                        whitelisted=(key in wl_keys or app_basename(orig_path) in wl_names),
                        protected=is_protected_app(orig_path),
                    )

            # Ensure manually whitelisted apps appear even if currently idle
            for raw_wl in whitelist:
                if not raw_wl:
                    continue
                key = normalize_app_key(raw_wl)
                if key not in merged and not any(app_basename(p) == app_basename(raw_wl) for p in merged):
                    merged[key] = AppNetworkUsage(
                        name=os.path.basename(raw_wl),
                        exe_path=raw_wl,
                        connections=0,
                        paused=(key in paused_set),
                        whitelisted=True,
                        protected=is_protected_app(raw_wl),
                    )

            # Filter out protected Windows internals from cluttering the user list
            visible = [a for a in merged.values() if not a.protected]
            visible.sort(
                key=lambda a: (
                    0 if a.whitelisted else 1,
                    0 if a.paused else 1,
                    -a.rate_kbps,
                    -a.connections,
                    a.name.casefold(),
                )
            )
            self._apps = visible
            return list(self._apps)

    def get_snapshot(self) -> List[AppNetworkUsage]:
        with self._lock:
            return list(self._apps)

    def pause_app(self, exe_path: str) -> None:
        with self._lock:
            self.backend.pause_program(exe_path)
            self._paused_paths[normalize_app_key(exe_path)] = exe_path

    def resume_app(self, exe_path: str) -> None:
        with self._lock:
            self.backend.resume_program(exe_path)
            self._paused_paths.pop(normalize_app_key(exe_path), None)

    def set_focus_mode(self, enabled: bool, whitelist: List[str]) -> Tuple[int, int]:
        """Enable/disable Focus Mode (pauses every active non-whitelisted app).

        Returns (paused_count, resumed_count).
        """
        with self._lock:
            if not enabled:
                prev_count = len(self.backend.list_paused_programs())
                self.backend.restore_all_programs()
                self._paused_paths.clear()
                self.focus_mode = False
                return 0, prev_count

            apps = self.refresh(whitelist)
            wl_keys = {normalize_app_key(w) for w in whitelist if w}
            wl_names = {app_basename(w) for w in whitelist if w and os.sep not in w and "/" not in w}

            paused_count = 0
            resumed_count = 0
            for app in apps:
                if app.protected:
                    continue
                key = normalize_app_key(app.exe_path)
                is_wl = key in wl_keys or app_basename(app.exe_path) in wl_names
                if is_wl:
                    if app.paused:
                        self.backend.resume_program(app.exe_path)
                        self._paused_paths.pop(key, None)
                        resumed_count += 1
                else:
                    if not app.paused and (os.sep in app.exe_path or "/" in app.exe_path):
                        self.backend.pause_program(app.exe_path)
                        self._paused_paths[key] = app.exe_path
                        paused_count += 1
            self.focus_mode = True
            return paused_count, resumed_count

    def has_session_blocks(self) -> bool:
        with self._lock:
            return bool(self.focus_mode or self._paused_paths)

    def restore_all(self) -> int:
        with self._lock:
            count = len(self.backend.list_paused_programs())
            self.backend.restore_all_programs()
            self._paused_paths.clear()
            self.focus_mode = False
            return count
