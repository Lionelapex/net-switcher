"""Real-time hardware NIC throughput telemetry via Windows iphlpapi.dll (GetIfEntry2)."""

from __future__ import annotations

import ctypes
import math
import os
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict, List, Optional, Tuple

if os.name == "nt":
    from ctypes import wintypes

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.ULONG),
            ("Data2", wintypes.USHORT),
            ("Data3", wintypes.USHORT),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class _MIB_IF_ROW2(ctypes.Structure):
        _fields_ = [
            ("InterfaceLuid", ctypes.c_uint64),
            ("InterfaceIndex", wintypes.ULONG),
            ("InterfaceGuid", _GUID),
            ("Alias", wintypes.WCHAR * 257),
            ("Description", wintypes.WCHAR * 257),
            ("PhysicalAddressLength", wintypes.ULONG),
            ("PhysicalAddress", ctypes.c_ubyte * 32),
            ("PermanentPhysicalAddress", ctypes.c_ubyte * 32),
            ("Mtu", wintypes.ULONG),
            ("Type", wintypes.ULONG),
            ("TunnelType", wintypes.ULONG),
            ("MediaType", wintypes.ULONG),
            ("PhysicalMediumType", wintypes.ULONG),
            ("AccessType", wintypes.ULONG),
            ("DirectionType", wintypes.ULONG),
            ("InterfaceAndOperStatusFlags", ctypes.c_ubyte),
            ("OperStatus", wintypes.ULONG),
            ("AdminStatus", wintypes.ULONG),
            ("MediaConnectState", wintypes.ULONG),
            ("NetworkGuid", _GUID),
            ("ConnectionType", wintypes.ULONG),
            ("TransmitLinkSpeed", ctypes.c_uint64),
            ("ReceiveLinkSpeed", ctypes.c_uint64),
            ("InOctets", ctypes.c_uint64),
            ("InUcastPkts", ctypes.c_uint64),
            ("InNUcastPkts", ctypes.c_uint64),
            ("InDiscards", ctypes.c_uint64),
            ("InErrors", ctypes.c_uint64),
            ("InUnknownProtos", ctypes.c_uint64),
            ("InUcastOctets", ctypes.c_uint64),
            ("InMulticastOctets", ctypes.c_uint64),
            ("InBroadcastOctets", ctypes.c_uint64),
            ("OutOctets", ctypes.c_uint64),
            ("OutUcastPkts", ctypes.c_uint64),
            ("OutNUcastPkts", ctypes.c_uint64),
            ("OutDiscards", ctypes.c_uint64),
            ("OutErrors", ctypes.c_uint64),
            ("OutUcastOctets", ctypes.c_uint64),
            ("OutMulticastOctets", ctypes.c_uint64),
            ("OutBroadcastOctets", ctypes.c_uint64),
            ("OutQLen", ctypes.c_uint64),
        ]

    try:
        _IPHLPAPI = ctypes.WinDLL("iphlpapi")
    except OSError:
        _IPHLPAPI = None
else:
    _IPHLPAPI = None


def read_nic_octets(if_index: int) -> Optional[Tuple[int, int]]:
    """Read (InOctets, OutOctets) for a Windows interface index via GetIfEntry2."""
    if _IPHLPAPI is None or if_index <= 0:
        return None
    row = _MIB_IF_ROW2()
    row.InterfaceIndex = int(if_index)
    ret = _IPHLPAPI.GetIfEntry2(ctypes.byref(row))
    if ret != 0:
        return None
    return int(row.InOctets), int(row.OutOctets)


@dataclass
class LinkTelemetry:
    key: str
    down_mbps: float = 0.0
    up_mbps: float = 0.0
    peak_down_mbps: float = 0.0
    peak_up_mbps: float = 0.0
    history_down: List[float] = field(default_factory=list)
    history_up: List[float] = field(default_factory=list)


class ThroughputMonitor:
    """Samples hardware NIC throughput once per second with rolling sparkline history."""

    def __init__(
        self,
        get_if_indices: Callable[[], Dict[str, Optional[int]]],
        interval_sec: float = 1.0,
        history_len: int = 45,
        demo_mode: bool = False,
        reader_fn: Callable[[int], Optional[Tuple[int, int]]] = read_nic_octets,
    ) -> None:
        self._get_if_indices = get_if_indices
        self.interval_sec = max(0.5, float(interval_sec))
        self.history_len = history_len
        self.demo_mode = demo_mode
        self._reader_fn = reader_fn

        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._tick = 0
        self.on_bytes = None

        self._prev_if: Dict[str, Optional[int]] = {"ethernet": None, "wifi": None}
        self._prev_octets: Dict[str, Optional[Tuple[int, int, float]]] = {"ethernet": None, "wifi": None}
        self._hist_down: Dict[str, Deque[float]] = {
            "ethernet": deque([0.0] * history_len, maxlen=history_len),
            "wifi": deque([0.0] * history_len, maxlen=history_len),
        }
        self._hist_up: Dict[str, Deque[float]] = {
            "ethernet": deque([0.0] * history_len, maxlen=history_len),
            "wifi": deque([0.0] * history_len, maxlen=history_len),
        }
        self._current: Dict[str, LinkTelemetry] = {
            "ethernet": LinkTelemetry(key="ethernet", history_down=[0.0] * history_len, history_up=[0.0] * history_len),
            "wifi": LinkTelemetry(key="wifi", history_down=[0.0] * history_len, history_up=[0.0] * history_len),
        }

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, name="NetSwitcherTelemetry", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_evt.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def get_snapshot(self) -> Dict[str, LinkTelemetry]:
        with self._lock:
            return {
                k: LinkTelemetry(
                    key=v.key,
                    down_mbps=v.down_mbps,
                    up_mbps=v.up_mbps,
                    peak_down_mbps=v.peak_down_mbps,
                    peak_up_mbps=v.peak_up_mbps,
                    history_down=list(v.history_down),
                    history_up=list(v.history_up),
                )
                for k, v in self._current.items()
            }

    def sample_once(self) -> Dict[str, LinkTelemetry]:
        indices = self._get_if_indices()
        now = time.monotonic()
        self._tick += 1

        with self._lock:
            for key in ("ethernet", "wifi"):
                if_idx = indices.get(key)
                down_mbps = 0.0
                up_mbps = 0.0

                if self.demo_mode and if_idx is not None:
                    # Realistic gentle wave for demo preview
                    phase = self._tick * 0.45 + (0.0 if key == "ethernet" else 1.7)
                    base_d = 185.0 if key == "ethernet" else 42.0
                    base_u = 28.0 if key == "ethernet" else 11.5
                    down_mbps = max(0.0, round(base_d + math.sin(phase) * (base_d * 0.32), 1))
                    up_mbps = max(0.0, round(base_u + math.cos(phase * 0.8) * (base_u * 0.25), 1))
                elif if_idx is not None:
                    if self._prev_if.get(key) != if_idx:
                        self._hist_down[key] = deque([0.0] * self.history_len, maxlen=self.history_len)
                        self._hist_up[key] = deque([0.0] * self.history_len, maxlen=self.history_len)
                        self._current[key] = LinkTelemetry(key=key)
                        self._prev_if[key] = if_idx
                        self._prev_octets[key] = None
                    sample = self._reader_fn(if_idx)
                    if sample is not None:
                        rx_bytes, tx_bytes = sample
                        prev = self._prev_octets.get(key)
                        self._prev_octets[key] = (rx_bytes, tx_bytes, now)
                        if prev is not None:
                            prev_rx, prev_tx, prev_t = prev
                            dt = now - prev_t
                            if dt > 0.05 and rx_bytes >= prev_rx and tx_bytes >= prev_tx:
                                if self.on_bytes:
                                    self.on_bytes(key, rx_bytes - prev_rx, tx_bytes - prev_tx)
                                down_mbps = round(((rx_bytes - prev_rx) * 8.0) / (dt * 1_000_000.0), 2)
                                up_mbps = round(((tx_bytes - prev_tx) * 8.0) / (dt * 1_000_000.0), 2)
                else:
                    self._prev_octets[key] = None

                if self.demo_mode and self.on_bytes:
                    self.on_bytes(key, int(down_mbps * 125000 * self.interval_sec), int(up_mbps * 125000 * self.interval_sec))
                self._hist_down[key].append(down_mbps)
                self._hist_up[key].append(up_mbps)
                cur = self._current[key]
                cur.down_mbps = down_mbps
                cur.up_mbps = up_mbps
                cur.peak_down_mbps = max(cur.peak_down_mbps, down_mbps)
                cur.peak_up_mbps = max(cur.peak_up_mbps, up_mbps)
                cur.history_down = list(self._hist_down[key])
                cur.history_up = list(self._hist_up[key])

        return self.get_snapshot()

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            try:
                self.sample_once()
            except Exception:
                pass
            self._stop_evt.wait(self.interval_sec)
