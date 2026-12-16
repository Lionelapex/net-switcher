"""Routing decisions apply only to connections that use the local proxy."""

from __future__ import annotations

import math
import os
import re


def client_name(peer):
    """Resolve the local client side of one loopback connection."""
    if not peer or peer[0] != "127.0.0.1":
        return ""
    try:
        import psutil
        for row in psutil.net_connections(kind="tcp4"):
            if row.pid and row.laddr and row.laddr.port == peer[1] and row.laddr.ip == peer[0]:
                return os.path.basename(psutil.Process(row.pid).name()).casefold()
    except (ImportError, OSError, RuntimeError):
        return ""
    except Exception:
        return ""
    return ""


def host_rule(host, rules):
    host = host.lower().rstrip(".")
    while host:
        if "host:" + host in rules:
            return rules["host:" + host]
        host = host.partition(".")[2]
    return None


def capacity(text):
    m = re.search(r"([\d.,]+)\s*([gmk]?)bps", text, re.I)
    if not m:
        return 50.0
    return max(1, float(m[1].replace(",", ".")) * {"g": 1000, "m": 1, "k": .001, "": .000001}[m[2].lower()])


def adaptive_split(adapters, health, telemetry, stats, previous):
    """Estimate spare capacity from observed throughput, delay, failures and open streams."""
    scores = []
    for key in ("ethernet", "wifi"):
        a, h, t = adapters[key], health[key], telemetry[key]
        if not a or not a.is_up or (h.last_checked and not h.online):
            scores.append(0.0)
            continue
        speed = capacity(a.link_speed)
        # Link rate is only a starting estimate, never a claim of WAN bandwidth.
        estimate = min(speed, max(1, speed * .08, t.peak_down_mbps * 1.15))
        demand = t.down_mbps + t.up_mbps
        spare = max(estimate * .08, estimate - demand)
        delay = 1 + (h.latency_ms or 30) / 75 + (h.jitter_ms or 0) / 15
        confidence = max(.08, 1 - h.loss_pct / 100)
        scores.append(math.sqrt(spare) * confidence / delay / (1 + stats[key].active_connections * .1))
    if not all(scores):
        return (100 if scores[0] else 0) if any(scores) else previous
    target = max(5, min(95, 100 * scores[0] / sum(scores)))
    return round(previous * .55 + target * .45)
