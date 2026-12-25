"""Tracks PC uptime, accumulates kWh / cost, persists history, fires budget alerts."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, date, time as dtime, timedelta
from pathlib import Path
from typing import Callable, Dict, Optional

from electricity import TariffConfig, cost_for_pc, day_peak_kwh, peak_seconds
from power import PowerMeter, PowerSnapshot
from system_uptime import last_session_start, session_uptime_s


def _user_data_dir() -> Path:
    """Per-user app data dir. Survives uninstall/reinstall.

    On Windows: %LOCALAPPDATA%\\BiddutMeter\\
    On macOS: ~/Library/Application Support/BiddutMeter/
    """
    if sys.platform == "darwin":
        d = Path.home() / "Library" / "Application Support" / "BiddutMeter"
        d.mkdir(parents=True, exist_ok=True)
        return d
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if base:
        d = Path(base) / "BiddutMeter"
    else:
        d = Path.home() / ".biddutmeter"
    d.mkdir(parents=True, exist_ok=True)
    return d


_USER_DIR = _user_data_dir()
DATA_FILE = _USER_DIR / "data.json"
CONFIG_FILE = _USER_DIR / "config.json"


def _migrate_legacy_state() -> None:
    """If older versions wrote config/data next to the EXE, move them here."""
    candidates: list[Path] = []
    try:
        candidates.append(Path(__file__).parent)
    except Exception:
        pass
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).parent)
    for cand in candidates:
        for name, target in (("config.json", CONFIG_FILE),
                              ("data.json", DATA_FILE)):
            src = cand / name
            if src == target:
                continue
            try:
                if src.exists() and not target.exists():
                    target.write_bytes(src.read_bytes())
                    src.unlink()
            except Exception:
                pass


_migrate_legacy_state()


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
    last_tracked_ts: float = 0.0   # epoch seconds of the last accumulated poll

    def to_dict(self) -> dict:
        return {
            "first_run": self.first_run,
            "total_runtime_s": self.total_runtime_s,
            "total_kwh": self.total_kwh,
            "daily": self.daily,
            "notified_levels_by_month": self.notified_levels_by_month,
            "last_tracked_ts": self.last_tracked_ts,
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
                    last_tracked_ts=float(d.get("last_tracked_ts", 0.0)),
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
        on_catch_up: Optional[Callable[[float, float, float], None]] = None,
    ):
        self.meter = meter
        self.config = config
        self.data = data
        self.on_snapshot = on_snapshot
        self.on_budget_breach = on_budget_breach
        self.on_catch_up = on_catch_up   # (hours, kwh, tk) once on startup

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Session-only counters (since process start)
        self._session_start = time.time()
        self._session_runtime_s = 0.0
        self._session_kwh = 0.0
        self._session_peak_kwh = 0.0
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
            return cost_for_pc(self._session_kwh, self.config.tariff,
                               self._session_peak_kwh)

    def today_runtime_s(self) -> float:
        with self._lock:
            return self.data.daily.get(_today_key(), {}).get("runtime_s", 0.0)

    def today_kwh(self) -> float:
        with self._lock:
            return self.data.daily.get(_today_key(), {}).get("kwh", 0.0)

    def today_cost_tk(self) -> float:
        with self._lock:
            peak = day_peak_kwh(self.data.daily.get(_today_key(), {}))
        return cost_for_pc(self.today_kwh(), self.config.tariff, peak)

    def month_kwh(self) -> float:
        prefix = _today_key()[:7]  # "YYYY-MM"
        with self._lock:
            return sum(v.get("kwh", 0.0) for k, v in self.data.daily.items() if k.startswith(prefix))

    def month_cost_tk(self) -> float:
        prefix = _today_key()[:7]
        with self._lock:
            peak = sum(day_peak_kwh(v) for k, v in self.data.daily.items() if k.startswith(prefix))
        return cost_for_pc(self.month_kwh(), self.config.tariff, peak)

    def last_snapshot(self) -> Optional[PowerSnapshot]:
        with self._lock:
            return self._last_snapshot

    def pc_boot_uptime_s(self) -> float:
        """Time since the PC was actually turned on this session.

        On Windows, accounts for Fast Startup hibernate-resume and sleep wake
        so the number matches when the user pressed power, not the original
        cold-boot timestamp.
        """
        return session_uptime_s()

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
        # Warmup: take throwaway snapshots so CPU% / NVML readings stabilise.
        # Live snapshots are exposed during this phase (GUI shows wattage),
        # but nothing is accumulated yet — we don't want to double-count or
        # miscalc with default PSU efficiency before the wizard finishes.
        try:
            self.meter.snapshot()
            time.sleep(self.config.poll_interval_s)
            warm = self.meter.snapshot()
            with self._lock:
                self._last_snapshot = warm
        except Exception:
            warm = None

        # If the user hasn't finished the first-run wizard yet, hold off on
        # the catch-up calculation. Keep refreshing the live snapshot so the
        # GUI still shows current wattage during the wizard.
        while not self._stop.is_set() and not self.config.first_run_complete:
            try:
                warm = self.meter.snapshot()
                with self._lock:
                    self._last_snapshot = warm
                if self.on_snapshot:
                    try:
                        self.on_snapshot(warm)
                    except Exception:
                        pass
            except Exception:
                pass
            self._stop.wait(self.config.poll_interval_s)

        if self._stop.is_set():
            return

        # Wizard done — run catch-up with the user's actual config values
        try:
            self._catch_up(warm)
        except Exception as e:
            print(f"[tracker] catch-up error: {e}")

        last_t = time.time()
        prev_snap = warm or self.meter.snapshot()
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
            now = time.time()
            peak = kwh * peak_seconds(now - dt, now) / dt if dt > 0 else 0.0
            self._session_peak_kwh += peak
            day["peak_kwh"] = day_peak_kwh(day) + peak
            day["kwh"] += kwh
            # Also keep per-day cost as a snapshot — useful for history charts
            day["cost_tk"] = cost_for_pc(day["kwh"], self.config.tariff,
                                         day["peak_kwh"])

    def _flush(self) -> None:
        with self._lock:
            try:
                self.data.last_tracked_ts = time.time()
                self.data.save()
            except Exception as e:
                print(f"[tracker] save error: {e}")

    # --- retroactive catch-up -----------------------------------------------

    def _catch_up(self, snap: Optional[PowerSnapshot]) -> None:
        """Account for time the PC was on but Biddut Meter wasn't tracking.

        Strategy:
          - Start of unaccounted span = max(last_tracked_ts, last_session_start).
            (max ensures we don't bill time the PC was off / hibernated.)
          - Estimate average wattage using the current stable snapshot.
          - Apportion the energy across calendar days (split at midnight).
          - Add to data.daily / totals.

        Uses last_session_start (event-log aware) instead of psutil.boot_time so
        that Fast Startup / sleep wakes don't cause us to back-fill time when
        the PC was actually off.

        Skips silently if the gap is under a minute.
        """
        session_start = last_session_start()
        now = time.time()
        last = self.data.last_tracked_ts or 0.0

        start = max(last, session_start)
        gap = now - start
        if gap < 60:
            return

        # Estimate watts — prefer the warmed snapshot, fall back to idle sum
        if snap is not None and snap.total_watts > 0:
            watts = snap.total_watts
        else:
            idle_sum = sum(c.idle_watts for c in self.meter.components)
            watts = idle_sum / self.meter.psu_efficiency

        added_kwh = 0.0
        added_s = 0.0
        added_peak = 0.0

        with self._lock:
            cur = start
            while cur < now:
                day_obj = date.fromtimestamp(cur)
                # Next midnight (local time)
                next_midnight_dt = datetime.combine(day_obj + timedelta(days=1),
                                                    dtime.min)
                next_midnight = next_midnight_dt.timestamp()
                seg_end = min(next_midnight, now)
                seg_s = max(0.0, seg_end - cur)
                seg_kwh = watts * seg_s / 3600.0 / 1000.0

                key = day_obj.isoformat()
                day = self.data.daily.setdefault(
                    key, {"runtime_s": 0.0, "kwh": 0.0})
                seg_peak = watts * peak_seconds(cur, seg_end) / 3600.0 / 1000.0
                day["runtime_s"] += seg_s
                day["peak_kwh"] = day_peak_kwh(day) + seg_peak
                day["kwh"] += seg_kwh
                day["cost_tk"] = cost_for_pc(day["kwh"], self.config.tariff,
                                             day["peak_kwh"])
                added_peak += seg_peak
                self.data.total_runtime_s += seg_s
                self.data.total_kwh += seg_kwh

                added_s += seg_s
                added_kwh += seg_kwh
                cur = seg_end

            self.data.last_tracked_ts = now
            try:
                self.data.save()
            except Exception as e:
                print(f"[tracker] catch-up save error: {e}")

        added_tk = cost_for_pc(added_kwh, self.config.tariff, added_peak)
        hours = added_s / 3600.0
        print(f"[tracker] caught up {hours:.2f} h of prior uptime "
              f"-> {added_kwh:.3f} kWh (~Tk {added_tk:.2f}) at {watts:.0f} W")
        if self.on_catch_up:
            try:
                self.on_catch_up(hours, added_kwh, added_tk)
            except Exception:
                pass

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
