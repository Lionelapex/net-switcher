"""Recovery journal, event history and monthly interface counters."""

from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import DATA, LINKS, atomic_write


def capture(adapters):
    return {a.guid or a.name: dict(name=a.name, enabled=a.status.lower() != "disabled",
                                  auto=a.auto_metric, metric=a.metric) for a in adapters if a}


class Recovery:
    """Write original settings before touching Windows. Keep them until restore succeeds."""

    def __init__(self, backend, demo, path=None):
        self.backend = backend
        self.path = Path(path) if path else (None if demo else DATA / "recovery.json")
        self.data = {}
        self.error = ""
        if self.path is None:
            self.data = getattr(backend, "_recovery", {})
        elif self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or not isinstance(data.get("adapters"), dict):
                    raise ValueError("Unrecognized recovery data")
                self.data = data
            except (OSError, ValueError) as exc:
                self.error = f"Cannot read recovery data. Kept the file for repair. {exc}"

    def store(self, data):
        if self.error:
            raise RuntimeError(self.error)
        if self.path is None:
            self.backend._recovery = data
        elif data:
            atomic_write(self.path, data)
        else:
            self.path.unlink(missing_ok=True)
        self.data = data

    def protect(self, snapshot, proxy=None):
        old = self.data
        data = dict(old, adapters={**snapshot, **old.get("adapters", {})})
        if proxy is not None and "proxy" not in data:
            data["proxy"] = proxy
        if data != old:
            self.store(data)

    def restore_adapters(self, saved):
        if not saved:
            return
        errors = []
        existing = {a.guid or a.name: a for a in self.backend.list_adapters()}
        for identity, original in saved.items():
            a = existing.get(identity)
            if not a:
                errors.append(f"Reconnect {original['name']} to finish restoring it.")
                continue
            try:
                disabled = a.status.lower() == "disabled"
                need_metric = original["auto"] != a.auto_metric or (
                    not original["auto"] and original["metric"] is not None and a.metric != original["metric"])
                if disabled and (original["enabled"] or need_metric):
                    self.backend.set_adapter_enabled(a.name, True)
                    disabled = False
                try:
                    if need_metric:
                        if original["auto"]:
                            self.backend.reset_interface_metric(a.if_index)
                        elif original["metric"] is not None:
                            self.backend.set_interface_metric(a.if_index, original["metric"])
                finally:
                    if not original["enabled"] and not disabled:
                        self.backend.set_adapter_enabled(a.name, False)
            except Exception as exc:
                errors.append(f"{a.name}: {exc}")
        if not errors:
            actual = capture(self.backend.list_adapters())
            for identity, expected in saved.items():
                after = actual.get(identity)
                if not after or after["enabled"] != expected["enabled"]:
                    errors.append(f"Could not verify the enabled state of {expected['name']}.")
                elif expected["enabled"] and (after["auto"] != expected["auto"] or (
                        not expected["auto"] and expected["metric"] is not None and after["metric"] != expected["metric"])):
                    errors.append(f"Could not verify the restored priority of {expected['name']}.")
        if errors:
            raise RuntimeError(" ".join(errors))

    def restore_proxy(self, original):
        if original is None:
            return
        if self.backend.get_system_proxy() != original:
            self.backend.set_system_proxy(**original)
        if self.backend.get_system_proxy() != original:
            raise RuntimeError("Windows did not restore the proxy. Try Emergency restore again.")


def billing_period(day, today=None):
    today = today or date.today()
    start = today.replace(day=day)
    if start > today:
        start = (today.replace(day=1) - timedelta(days=1)).replace(day=day)
    return start.isoformat()


class History:
    """A bounded local ledger. Only count measured bytes, never integrate rounded rates."""

    def __init__(self, demo, folder=None):
        self.path = Path(folder) / "history.json" if folder else (None if demo else DATA / "history.json")
        self.lock = threading.RLock()
        self.data = {}
        self.last_write = 0
        self.error = ""
        if self.path and self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data["events"], list) or not isinstance(data["days"], dict):
                    raise ValueError("Invalid usage history")
                if not all(isinstance(e, str) for e in data["events"]):
                    raise ValueError("Invalid records")
                if not all(isinstance(totals, dict) and all(type(v) is int and v >= 0 for v in totals.values())
                           for totals in data["days"].values()):
                    raise ValueError("Invalid counters")
                self.data = data
            except (ValueError, OSError, TypeError, KeyError):
                self.error = "History could not be read. Usage is incomplete."
        self.data.setdefault("events", [])
        self.data.setdefault("days", {})

    def flush(self, force=True):
        with self.lock:
            if self.path and (force or time.monotonic() - self.last_write > 15):
                self.last_write = time.monotonic()
                try:
                    atomic_write(self.path, self.data)
                except OSError as exc:
                    self.error = f"Cannot save history: {exc}"

    def event(self, text):
        with self.lock:
            self.data["events"] = (self.data["events"] + [datetime.now().strftime("%Y-%m-%d %H:%M:%S  ") + text])[-1000:]
            self.flush(False)

    def events(self):
        with self.lock:
            return list(self.data["events"])

    def clear_events(self):
        with self.lock:
            self.data["events"].clear()
            self.flush()

    def add(self, key, rx, tx):
        with self.lock:
            days = self.data["days"]
            if len(days) > 63:
                del days[min(days)]
            day = days.setdefault(date.today().isoformat(), {})
            day[key] = day.get(key, 0) + max(rx, 0) + max(tx, 0)
            self.flush(False)

    def usage(self, cycle_day):
        with self.lock:
            start = billing_period(cycle_day)
            return {key: sum(d.get(key, 0) for stamp, d in self.data["days"].items() if stamp >= start)
                    for key in LINKS}

    def reset_wifi(self, cycle_day):
        with self.lock:
            for stamp, d in self.data["days"].items():
                if stamp >= billing_period(cycle_day):
                    d.pop("wifi", None)
            self.flush()
