"""Persistent configuration management for NetSwitcher."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


def get_default_config_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("APPDATA") or Path.home())
        return base / "NetSwitcher" / "config.json"
    return Path(__file__).resolve().parent.parent / "config.json"


DEFAULT_CONFIG_PATH = get_default_config_path()


@dataclass
class AppConfig:
    ethernet_adapter: str = ""
    wifi_adapter: str = ""
    switch_strategy: str = "metric"  # "metric" | "strict"
    auto_failover: bool = True
    failover_threshold: int = 3
    health_interval_sec: float = 3.0
    balance_policy: str = "sticky_host"  # "sticky_host" | "round_robin" | "weighted"
    ethernet_weight: int = 50  # 0..100; wifi weight is 100 - ethernet_weight
    http_proxy_port: int = 10808
    socks_proxy_port: int = 10809
    ethernet_pin_port: int = 10810
    wifi_pin_port: int = 10811
    apply_system_proxy: bool = False
    theme: str = "obsidian_amber"

    def save(self, path: Path = DEFAULT_CONFIG_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path = DEFAULT_CONFIG_PATH) -> "AppConfig":
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        valid_fields = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        return cls(**filtered)
