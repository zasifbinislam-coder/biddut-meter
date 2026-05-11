"""Tracks PC uptime, accumulates kWh / cost, persists history, fires budget alerts."""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, date
from pathlib import Path
from typing import Callable, Dict, Optional

import psutil

from electricity import TariffConfig, cost_for_pc
from power import PowerMeter, PowerSnapshot


DATA_FILE = Path(__file__).parent / "data.json"
CONFIG_FILE = Path(__file__).parent / "config.json"


# ----------------------------- Config -----------------------------------------

@dataclass
class AppConfig:
    budget_tk_monthly: float = 500.0
    poll_interval_s: float = 2.0
    tariff: TariffConfig = field(default_factory=TariffConfig)
    notify_on_breach: bool = True
    notify_step_tk: float = 50.0       # re-notify every +50 Tk above budget
    autostart_minimised: bool = False
    psu_efficiency: float = 0.85       # 80+ Bronze equivalent (conservative default)
    psu_rating: str = "unknown"        # white/bronze/silver/gold/platinum/titanium/unknown
    psu_brand: str = ""
    psu_model: str = ""
    psu_watts: int = 0
    first_run_complete: bool = False   # first-run wizard finished?

    def to_dict(self) -> dict:
        return {
            "budget_tk_monthly": self.budget_tk_monthly,
            "poll_interval_s": self.poll_interval_s,
            "tariff": self.tariff.to_dict(),
            "notify_on_breach": self.notify_on_breach,
            "notify_step_tk": self.notify_step_tk,
            "autostart_minimised": self.autostart_minimised,
            "psu_efficiency": self.psu_efficiency,
            "psu_rating": self.psu_rating,
            "psu_brand": self.psu_brand,
            "psu_model": self.psu_model,
            "psu_watts": self.psu_watts,
            "first_run_complete": self.first_run_complete,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "AppConfig":
        return cls(
            budget_tk_monthly=float(d.get("budget_tk_monthly", 500.0)),
            poll_interval_s=float(d.get("poll_interval_s", 2.0)),
            tariff=TariffConfig.from_dict(d.get("tariff", {})),
            notify_on_breach=bool(d.get("notify_on_breach", True)),
            notify_step_tk=float(d.get("notify_step_tk", 50.0)),
            autostart_minimised=bool(d.get("autostart_minimised", False)),
            psu_efficiency=float(d.get("psu_efficiency", 0.85)),
            psu_rating=str(d.get("psu_rating", "unknown")),
            psu_brand=str(d.get("psu_brand", "")),
            psu_model=str(d.get("psu_model", "")),
            psu_watts=int(d.get("psu_watts", 0)),
            first_run_complete=bool(d.get("first_run_complete", False)),
        )

    @classmethod
    def load(cls) -> "AppConfig":
        if CONFIG_FILE.exists():
            try:
                return cls.from_dict(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass
        cfg = cls()
        cfg.save()
        return cfg

    def save(self) -> None:
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG_FILE)


# ----------------------------- Data store -------------------------------------

@dataclass
class DataStore:
    first_run: str = ""
    total_runtime_s: float = 0.0
    total_kwh: float = 0.0
    daily: Dict[str, dict] = field(default_factory=dict)
    notified_levels_by_month: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "first_run": self.first_run,
            "total_runtime_s": self.total_runtime_s,
            "total_kwh": self.total_kwh,
            "daily": self.daily,
            "notified_levels_by_month": self.notified_levels_by_month,
        }

    @classmethod
    def load(cls) -> "DataStore":
        if DATA_FILE.exists():
            try:
                d = json.loads(DATA_FILE.read_text(encoding="utf-8"))
                return cls(
                    first_run=d.get("first_run", ""),
                    total_runtime_s=float(d.get("total_runtime_s", 0.0)),
                    total_kwh=float(d.get("total_kwh", 0.0)),
                    daily=d.get("daily", {}),
                    notified_levels_by_month=d.get("notified_levels_by_month", {}),
                )
            except Exception:
                pass
        ds = cls(first_run=datetime.now().isoformat(timespec="seconds"))
        ds.save()
        return ds

    def save(self) -> None:
        tmp = DATA_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, DATA_FILE)


# ----------------------------- Tracker thread ---------------------------------

class Tracker:
    """Polls the PowerMeter on a thread, accumulates usage, fires callbacks."""

    def __init__(
        self,
        meter: PowerMeter,
        config: AppConfig,
        data: DataStore,
        on_snapshot: Optional[Callable[[PowerSnapshot], None]] = None,
        on_budget_breach: Optional[Callable[[float, float], None]] = None,
    ):
        self.meter = meter
        self.config = config
        self.data = data
        self.on_snapshot = on_snapshot
        self.on_budget_breach = on_budget_breach

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Session-only counters (since process start)
        self._session_start = time.time()
        self._session_runtime_s = 0.0
        self._session_kwh = 0.0
        self._last_snapshot: Optional[PowerSnapshot] = None
        self._last_save = time.time()

    # --- public, thread-safe accessors --------------------------------------

    def session_uptime_s(self) -> float:
        with self._lock:
            return self._session_runtime_s

    def session_kwh(self) -> float:
        with self._lock:
            return self._session_kwh

    def session_cost_tk(self) -> float:
        with self._lock:
            return cost_for_pc(self._session_kwh, self.config.tariff)

    def today_runtime_s(self) -> float:
        with self._lock:
            return self.data.daily.get(_today_key(), {}).get("runtime_s", 0.0)

    def today_kwh(self) -> float:
        with self._lock:
            return self.data.daily.get(_today_key(), {}).get("kwh", 0.0)

    def today_cost_tk(self) -> float:
        return cost_for_pc(self.today_kwh(), self.config.tariff)

    def month_kwh(self) -> float:
        prefix = _today_key()[:7]  # "YYYY-MM"
        with self._lock:
            return sum(v.get("kwh", 0.0) for k, v in self.data.daily.items() if k.startswith(prefix))

    def month_cost_tk(self) -> float:
        return cost_for_pc(self.month_kwh(), self.config.tariff)

    def last_snapshot(self) -> Optional[PowerSnapshot]:
        with self._lock:
            return self._last_snapshot

    def pc_boot_uptime_s(self) -> float:
        """Time since Windows boot (not session-only)."""
        return time.time() - psutil.boot_time()

    # --- thread lifecycle ---------------------------------------------------

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._flush()

    # --- main loop ----------------------------------------------------------

    def _run(self) -> None:
        last_t = time.time()
        # First snapshot — discard dt because timestamps haven't settled
        prev_snap = self.meter.snapshot()
        time.sleep(self.config.poll_interval_s)
        while not self._stop.is_set():
            try:
                snap = self.meter.snapshot()
                now = time.time()
                dt = max(0.0, min(now - last_t, 60.0))  # cap dt to avoid sleep/lid spikes
                last_t = now

                # Average watts over the interval
                avg_w = (prev_snap.total_watts + snap.total_watts) / 2.0
                kwh = avg_w * dt / 3600.0 / 1000.0

                self._accumulate(dt, kwh, snap)
                prev_snap = snap

                # Save every ~10s so force-kills don't lose much
                if now - self._last_save > 10:
                    self._flush()
                    self._last_save = now

                # Budget check
                self._check_budget()

                if self.on_snapshot:
                    try:
                        self.on_snapshot(snap)
                    except Exception:
                        pass
            except Exception as e:
                # Don't let the worker die silently — but don't crash the app
                print(f"[tracker] poll error: {e}")
            self._stop.wait(self.config.poll_interval_s)

    def _accumulate(self, dt: float, kwh: float, snap: PowerSnapshot) -> None:
        with self._lock:
            self._last_snapshot = snap
            self._session_runtime_s += dt
            self._session_kwh += kwh
            self.data.total_runtime_s += dt
            self.data.total_kwh += kwh
            key = _today_key()
            day = self.data.daily.setdefault(key, {"runtime_s": 0.0, "kwh": 0.0})
            day["runtime_s"] += dt
            day["kwh"] += kwh
            # Also keep per-day cost as a snapshot — useful for history charts
            day["cost_tk"] = cost_for_pc(day["kwh"], self.config.tariff)

    def _flush(self) -> None:
        with self._lock:
            try:
                self.data.save()
            except Exception as e:
                print(f"[tracker] save error: {e}")

    # --- budget alerts ------------------------------------------------------

    def _check_budget(self) -> None:
        if not self.config.notify_on_breach:
            return
        month_key = _today_key()[:7]
        cost = self.month_cost_tk()
        budget = self.config.budget_tk_monthly
        if cost < budget:
            return
        already = self.data.notified_levels_by_month.get(month_key, 0.0)
        # Compute the next threshold we should fire at: budget, budget+step, budget+2*step ...
        overshoot = cost - budget
        steps_passed = int(overshoot // self.config.notify_step_tk)
        current_level = budget + steps_passed * self.config.notify_step_tk
        if current_level > already:
            self.data.notified_levels_by_month[month_key] = current_level
            self._flush()
            if self.on_budget_breach:
                try:
                    self.on_budget_breach(cost, budget)
                except Exception:
                    pass


def _today_key() -> str:
    return date.today().isoformat()


# ----------------------------- self-test --------------------------------------

if __name__ == "__main__":
    cfg = AppConfig.load()
    ds = DataStore.load()
    meter = PowerMeter()

    def on_breach(cost: float, budget: float):
        print(f"!! BUDGET ALERT: this month {cost:.2f} Tk vs budget {budget:.2f} Tk")

    t = Tracker(meter, cfg, ds, on_budget_breach=on_breach)
    t.start()
    try:
        for _ in range(5):
            time.sleep(2.5)
            print(f"session: {t.session_uptime_s():>5.1f}s | "
                  f"{t.session_kwh()*1000:>6.2f} Wh | "
                  f"{t.session_cost_tk():>6.3f} Tk | "
                  f"today total: {t.today_cost_tk():.2f} Tk | "
                  f"month total: {t.month_cost_tk():.2f} Tk")
    finally:
        t.stop()
        print("Saved.")
