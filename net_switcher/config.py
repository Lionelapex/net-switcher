"""Preferences and atomic local storage. No cloud or account required."""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

DATA = Path(os.getenv("APPDATA") or Path.home()) / "NetSwitcher"
DEFAULT_CONFIG_PATH = DATA / "config-v2.json" if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1] / "config.json"

POLICIES = ("sticky_host", "weighted", "round_robin", "adaptive")
LINKS = ("ethernet", "wifi")
PROFILES = {
    "Everyday": dict(mode="gaming", preference="ethernet", balance_policy="sticky_host", ethernet_weight=65, apply_system_proxy=False),
    "Gaming": dict(mode="gaming", preference="best", balance_policy="adaptive", ethernet_weight=70, apply_system_proxy=False),
    "Downloading": dict(mode="combined", preference="best", balance_policy="adaptive", ethernet_weight=50, apply_system_proxy=True),
    "Streaming": dict(mode="combined", preference="ethernet", balance_policy="sticky_host", ethernet_weight=85, apply_system_proxy=True),
}


def atomic_write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def parse_rules(text: str) -> dict[str, str]:
    """Match a proxy client's executable name or a DNS suffix. Most specific suffix wins."""
    import re
    rules = {}
    for row, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        left, sep, right = line.casefold().partition("=")
        left, right = left.strip(), right.strip()
        if not sep or right not in (*LINKS, "auto") or not (
            re.fullmatch(r"app:[^\\/:*?\"<>|=\r\n]+\.exe", left)
            or re.fullmatch(r"host:(?:[a-z0-9-]+\.)*[a-z0-9-]+", left)
        ):
            raise ValueError(f"Check routing rule on line {row}. Use app:browser.exe or host:example.com, then = wifi, ethernet or auto.")
        if left in rules:
            raise ValueError(f"Duplicate rule on line {row}.")
        rules[left] = right
    return rules


@dataclass
class AppConfig:
    ethernet_adapter: str = ""
    wifi_adapter: str = ""
    switch_strategy: str = "metric"
    auto_failover: bool = True
    failover_threshold: int = 3
    health_interval_sec: float = 1.5
    balance_policy: str = "sticky_host"
    ethernet_weight: int = 50
    http_proxy_port: int = 10808
    socks_proxy_port: int = 10809
    ethernet_pin_port: int = 10810
    wifi_pin_port: int = 10811
    apply_system_proxy: bool = False
    theme: str = "graphite"
    preference: str = "ethernet"
    return_after_sec: int = 30
    wifi_limit_gb: float = 0.0
    ethernet_mbps: float = 0.0
    wifi_mbps: float = 0.0
    cycle_day: int = 1
    rules: str = ""
    profiles: dict = field(default_factory=dict)
    app_whitelist: list = field(default_factory=list)
    minimize_to_tray: bool = False

    def validate(self):
        if self.switch_strategy not in ("metric", "strict") or self.balance_policy not in POLICIES:
            raise ValueError("Unknown switching or balancing method.")
        if self.switch_strategy == "strict":
            self.auto_failover = False
        if self.preference not in (*LINKS, "best"):
            raise ValueError("Choose a return preference.")
        if not (0 <= self.wifi_limit_gb <= 1e6 and math.isfinite(self.wifi_limit_gb) and 1 <= self.cycle_day <= 28):
            raise ValueError("Use a nonnegative GB limit and a billing day from 1 to 28.")
        if not (0 <= self.ethernet_weight <= 100 and 1 <= self.failover_threshold <= 10
                and 1 <= self.health_interval_sec <= 60 and 10 <= self.return_after_sec <= 600):
            raise ValueError("Switch settings are outside the supported range.")
        ports = [self.http_proxy_port, self.socks_proxy_port, self.ethernet_pin_port, self.wifi_pin_port]
        if not all(0 <= p <= 65535 for p in ports) or len(set(ports) - {0}) != sum(p != 0 for p in ports):
            raise ValueError("Each proxy needs a different port.")
        if not all(x == 0 or 0.1 <= x <= 100000 for x in (self.ethernet_mbps, self.wifi_mbps)):
            raise ValueError("Proxy limits must be zero or between 0.1 and 100000 Mbps.")
        parse_rules(self.rules)
        if not isinstance(self.app_whitelist, list) or not all(isinstance(x, str) and x.strip() for x in self.app_whitelist):
            raise ValueError("Invalid app whitelist entries.")
        for name, profile in self.profiles.items():
            if name not in PROFILES or not isinstance(profile, dict) or set(profile) != set(PROFILES[name]):
                raise ValueError("Invalid profile.")
            if (profile["mode"] not in (*LINKS, "gaming", "combined") or
                    profile["preference"] not in (*LINKS, "best") or profile["balance_policy"] not in POLICIES or
                    type(profile["ethernet_weight"]) is not int or not 0 <= profile["ethernet_weight"] <= 100 or
                    type(profile["apply_system_proxy"]) is not bool):
                raise ValueError("Invalid profile settings.")

    def save(self, path: Path = DEFAULT_CONFIG_PATH) -> None:
        self.validate()
        atomic_write(path, asdict(self))

    @classmethod
    def load(cls, path: Path = DEFAULT_CONFIG_PATH) -> "AppConfig":
        try:
            if path == DATA / "config-v2.json" and not path.exists():
                path = DATA / "config.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            cfg = cls()
            for key, default in asdict(cfg).items():
                value = data.get(key, default)
                if type(value) is type(default) or (type(default) is float and type(value) is int):
                    setattr(cfg, key, value)
            cfg.validate()
            return cfg
        except (OSError, TypeError, ValueError, AttributeError):
            return cls()
