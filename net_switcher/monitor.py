"""Background per-adapter internet health monitor (latency, jitter, packet loss & stability)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import socket
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Deque, Dict, List, Optional, Tuple


DEFAULT_PROBE_TARGETS: List[Tuple[str, int]] = [
    ("1.1.1.1", 443),
    ("8.8.8.8", 443),
]


@dataclass
class LinkHealth:
    key: str  # "ethernet" | "wifi"
    online: bool = False
    latency_ms: Optional[float] = None
    jitter_ms: Optional[float] = None
    loss_pct: float = 0.0
    stability_score: float = 0.0  # 0..100 higher is better
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    healthy_since: float = 0.0
    source: str = ""
    last_checked: float = 0.0
    error: str = ""


def compute_stability_score(
    online: bool,
    latency_ms: Optional[float],
    jitter_ms: Optional[float],
    loss_pct: float,
    is_ethernet: bool = False,
) -> float:
    """Return a 0..100 gaming/stability score (higher is more stable)."""
    if not online:
        return 0.0
    lat = latency_ms if latency_ms is not None else 150.0
    jit = jitter_ms if jitter_ms is not None else 0.0

    score = 100.0
    # Repeated failures to establish a TCP connection lower the score.
    score -= min(70.0, loss_pct * 1.4)
    # Penalize jitter (causes rubber-banding)
    score -= min(30.0, jit * 0.9)
    # Penalize high base latency smoothly
    if lat > 20.0:
        score -= min(35.0, (lat - 20.0) * 0.25)
    # Slight tie-breaker bonus for wired Ethernet over wireless
    if is_ethernet:
        score += 4.0
    return round(max(1.0, min(100.0, score)), 1)


def probe_tcp_from_ip(
    source_ip: str,
    targets: Optional[List[Tuple[str, int]]] = None,
    timeout: float = 1.0,
) -> Tuple[bool, Optional[float], str]:
    """Check internet connectivity by binding a TCP socket to source_ip."""
    if not source_ip:
        return False, None, "No IPv4 address"

    probe_list = targets or DEFAULT_PROBE_TARGETS
    last_err = ""
    for dest_ip, dest_port in probe_list:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.bind((source_ip, 0))
            start = time.perf_counter()
            sock.connect((dest_ip, dest_port))
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return True, round(elapsed_ms, 1), ""
        except OSError as exc:
            last_err = str(exc)
        finally:
            try:
                sock.close()
            except OSError:
                pass
    return False, None, last_err or "Probe failed"


class HealthMonitor:
    """Periodically checks Ethernet and Wi-Fi latency, jitter, packet loss, and stability."""

    def __init__(
        self,
        get_endpoints: Callable[[], Dict[str, Optional[str]]],
        on_update: Callable[[Dict[str, LinkHealth]], None],
        interval_sec: float = 3.0,
        probe_fn: Callable[[str], Tuple[bool, Optional[float], str]] = probe_tcp_from_ip,
        window_size: int = 10,
    ) -> None:
        self._get_endpoints = get_endpoints
        self._on_update = on_update
        self.interval_sec = max(1.0, float(interval_sec))
        self._probe_fn = probe_fn
        self._stop_evt = threading.Event()
        self._cycle = threading.Lock()
        self._origins = {}
        self._pool = None
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._results_window: Dict[str, Deque[bool]] = {
            "ethernet": deque(maxlen=window_size),
            "wifi": deque(maxlen=window_size),
        }
        self._lat_window: Dict[str, Deque[float]] = {
            "ethernet": deque(maxlen=window_size),
            "wifi": deque(maxlen=window_size),
        }
        self._health: Dict[str, LinkHealth] = {
            "ethernet": LinkHealth(key="ethernet"),
            "wifi": LinkHealth(key="wifi"),
        }

    def get_snapshot(self) -> Dict[str, LinkHealth]:
        with self._lock:
            return {k: LinkHealth(**v.__dict__) for k, v in self._health.items()}

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, name="NetSwitcherHealth", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_evt.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            if not self._thread.is_alive():
                self._thread = None
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None

    @staticmethod
    def _calc_jitter(samples: Deque[float]) -> Optional[float]:
        if len(samples) < 2:
            return 0.0 if len(samples) == 1 else None
        diffs = [abs(samples[i] - samples[i - 1]) for i in range(1, len(samples))]
        return round(sum(diffs) / len(diffs), 1)

    def check_once(self) -> Dict[str, LinkHealth]:
        if not self._cycle.acquire(blocking=False):
            return self.get_snapshot()
        try:
            return self._sample()
        finally:
            self._cycle.release()

    def _sample(self):
        endpoints = self._get_endpoints()
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="Health")
        probes = {key: self._pool.submit(self._probe_fn, ip) for key, ip in endpoints.items() if ip}
        now = time.time()
        updated: Dict[str, LinkHealth] = {}
        for key in ("ethernet", "wifi"):
            ip = endpoints.get(key)
            prev = self._health.get(key, LinkHealth(key=key))
            res_win = self._results_window[key]
            lat_win = self._lat_window[key]

            if self._origins.get(key) != ip:
                self._origins[key] = ip
                lat_win.clear()
                res_win.clear()
                prev = LinkHealth(key=key)
            if not ip:
                res_win.append(False)
                loss_pct = round((res_win.count(False) / len(res_win)) * 100.0, 1)
                health = LinkHealth(
                    key=key,
                    online=False,
                    latency_ms=None,
                    jitter_ms=None,
                    loss_pct=loss_pct,
                    stability_score=0.0,
                    consecutive_failures=prev.consecutive_failures + 1,
                    last_checked=now,
                    error="Disconnected / no IPv4",
                )
            else:
                try:
                    ok, latency, err = probes[key].result()
                except Exception as exc:
                    ok, latency, err = False, None, str(exc)
                res_win.append(ok)
                if ok and latency is not None:
                    lat_win.append(latency)
                loss_pct = round((res_win.count(False) / len(res_win)) * 100.0, 1)
                jitter = self._calc_jitter(lat_win) if ok else None
                score = compute_stability_score(
                    online=ok,
                    latency_ms=latency,
                    jitter_ms=jitter,
                    loss_pct=loss_pct,
                    is_ethernet=(key == "ethernet"),
                )
                health = LinkHealth(
                    key=key,
                    online=ok,
                    source=ip,
                    latency_ms=latency,
                    jitter_ms=jitter,
                    loss_pct=loss_pct,
                    consecutive_successes=prev.consecutive_successes + 1 if ok else 0,
                    healthy_since=(prev.healthy_since or time.monotonic()) if ok else 0,
                    stability_score=score,
                    consecutive_failures=0 if ok else prev.consecutive_failures + 1,
                    last_checked=now,
                    error=err,
                )
            updated[key] = health

        if self._stop_evt.is_set() or endpoints != self._get_endpoints():
            return self.get_snapshot()
        with self._lock:
            self._health = updated

        try:
            self._on_update(self.get_snapshot())
        except Exception as exc:
            if hasattr(self, "on_error"):
                self.on_error(str(exc))
        return self.get_snapshot()

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            started = time.monotonic()
            try:
                self.check_once()
            except Exception as exc:
                if self._stop_evt.is_set():
                    return
                if hasattr(self, "on_error"):
                    self.on_error(str(exc))
            self._stop_evt.wait(max(0.1, self.interval_sec - (time.monotonic() - started)))
