"""House meter: readings from the sensor on the home's incoming line.

The device (see firmware/) keeps its own daily totals and serves them as JSON
on GET /reading. This module reads, stores and prices them; meter_tab.py only
draws them.
"""
from __future__ import annotations

import json
import math
import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Dict, Optional, Tuple

from electricity import TariffConfig, cost_for_pc
from house import _user_dir

METER_FILE = _user_dir() / "meter.json"
POLL_INTERVAL_S = 5.0
TIMEOUT_S = 3.0
_MAX_REPLY_BYTES = 100_000

# The device is on the home network, so a system proxy must not be asked.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def normalise_address(text: str) -> str:
    """'  http://192.168.0.5/ ' -> '192.168.0.5'; '' means not set up."""
    text = text.strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    return text.split("/", 1)[0]


@dataclass
class Reading:
    v: float
    a: float
    w: float
    total_kwh: float
    days: Dict[str, dict]
    fake: bool = False   # from tools/fake_meter.py


def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or value < 0:
        raise ValueError(f"not a reading: {value!r}")
    return float(value)


def _days(raw) -> Dict[str, dict]:
    if not isinstance(raw, dict):
        raise ValueError("days is not an object")
    days = {}
    for key, day in raw.items():
        date.fromisoformat(key)
        if not isinstance(day, dict):
            raise ValueError("day is not an object")
        days[key] = {"kwh": _number(day.get("kwh")),
                     "peak_kwh": _number(day.get("peak_kwh"))}
    return days


def parse_reading(raw: bytes) -> Reading:
    """Raises ValueError for anything that is not the device's reply."""
    d = json.loads(raw)
    if not isinstance(d, dict):
        raise ValueError("reply is not an object")
    return Reading(*(_number(d.get(k)) for k in ("v", "a", "w", "total_kwh")),
                   days=_days(d.get("days")), fake=d.get("fake") is True)


class MeterStore:
    """The device address and the daily totals seen so far."""

    def __init__(self, path: Path):
        self.path = path
        self.address = ""
        self.days: Dict[str, dict] = {}
        self._lock = threading.Lock()   # the window and the poller both save

    @classmethod
    def load(cls, path: Path = METER_FILE) -> "MeterStore":
        store = cls(path)
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            store.address = normalise_address(str(d.get("address", "")))
            store.days = _days(d.get("days", {}))
        except Exception:
            pass   # no file yet, or a damaged one: the device resends its days
        return store

    def merge(self, reading: Reading) -> None:
        """For a date already stored, the larger figure wins."""
        days = dict(self.days)
        for key, new in reading.days.items():
            old = days.get(key, new)
            days[key] = {k: max(old[k], new[k]) for k in ("kwh", "peak_kwh")}
        self.days = days   # replaced whole, so the window never sees half

    def save(self) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"address": self.address, "days": self.days},
                                      indent=2), encoding="utf-8")
            os.replace(tmp, self.path)

    def kwh(self, prefix: str) -> Tuple[float, float]:
        """(kwh, peak_kwh) of the dates starting with `prefix`."""
        days = [d for key, d in self.days.items() if key.startswith(prefix)]
        return (sum((d["kwh"] for d in days), 0.0),
                sum((d["peak_kwh"] for d in days), 0.0))


def cost(kwh: float, peak_kwh: float, tariff: TariffConfig) -> float:
    """Tk for the whole house's units. In slab mode nothing is assumed to come
    before them. Fixed charges are not included."""
    return cost_for_pc(kwh, replace(tariff, baseline_household_kwh=0.0), peak_kwh)


class MeterClient:
    """Reads the device every few seconds on a background thread."""

    def __init__(self, store: MeterStore):
        self.store = store
        self.live: Optional[Reading] = None   # None: not answering, or not set up
        self.error = ""
        self.sensor_fault = False   # device answers, its PZEM does not
        self.view = store           # whose totals the page shows
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            self.poll_once()
            self._stop.wait(POLL_INTERVAL_S)

    def reset(self) -> None:
        """Forget what the last address said."""
        self.live, self.error, self.sensor_fault = None, "", False
        self.view = self.store

    def poll_once(self) -> None:
        address = self.store.address
        if not address:
            self.reset()
            return
        try:
            with _opener.open(f"http://{address}/reading", timeout=TIMEOUT_S) as r:
                reading = parse_reading(r.read(_MAX_REPLY_BYTES))
        except Exception as e:
            self.reset()
            self.error = str(e) or type(e).__name__
            self.sensor_fault = isinstance(e, urllib.error.HTTPError) and e.code == 503
            return
        self.live, self.error, self.sensor_fault = reading, "", False
        if reading.fake:   # made-up units stay in memory only
            view = MeterStore(self.store.path)
            view.merge(reading)
            self.view = view
            return
        self.view = self.store
        before = self.store.days
        self.store.merge(reading)
        if self.store.days != before:
            try:
                self.store.save()
            except OSError as e:
                print(f"[meter] save error: {e}")
