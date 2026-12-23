"""DPDC residential electricity tariff calculator (Bangladesh).

Tariff used: DPDC LT-A "Residential Domestic" schedule set by BERC, effective bill month June 2026.
This is the schedule that applies to ordinary household connections in Dhaka,
NOT factory / agricultural tariff.

Commercial and office connections (LT-E) are also supported: one flat rate of
15.36 Tk/kWh with no slabs. Commercial meters with time-of-use billing pay
18.43 from 5pm to 11pm and 13.82 the rest of the day ("commercial-tou").

DPDC slabs are *cumulative* — only the units that fall into a higher slab are
billed at that slab's rate. The slab a household lands in depends on its TOTAL
monthly consumption, so the PC's cost is the *marginal* cost on top of the rest
of the home's usage.

  Slab            Tk/kWh
  0 - 50          4.63   (lifeline: only if the month's TOTAL is <= 50)
  0 - 75          5.26
  76 - 200        8.50
  201 - 300       9.10
  301 - 400       9.62
  401 - 600       15.01
  > 600           17.35

On top of energy charges, a residential bill also includes:
  - Demand charge: ~42 Tk/kW/month (fixed)
  - Service charge: ~10 Tk/month (fixed)
  - Meter rent:     ~10-40 Tk/month (fixed)
  - VAT: 5% on the whole bill

The fixed charges don't depend on the PC, so we ignore them for marginal cost.
We just apply 5% VAT to the marginal energy charge.

Two modes:
  - tiered (default, recommended): uses the slab schedule above + your
    household's baseline monthly consumption. Honest marginal Tk/kWh.
  - flat: a single Tk/kWh rate. Use this if you'd rather just budget against
    a single number. Default flat rate (~8.00 Tk) matches typical Dhaka
    residential effective rates including VAT.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List


# DPDC residential (LT-A) slab tariff in Tk/kWh, effective June 2026.
# Energy charge only — VAT applied on top in cost_for_pc().
TARIFF_VERSION = "2026-06"
LIFELINE_LIMIT_KWH = 50
LIFELINE_RATE = 4.63
RESIDENTIAL_SLABS: List[tuple[int, float]] = [
    # (upper_bound_kwh, rate_tk_per_kwh)
    (75,    5.26),
    (200,   8.50),
    (300,   9.10),
    (400,   9.62),
    (600,  15.01),
    (10**9, 17.35),
]

# Default flat rate ~ effective residential rate including VAT for a household
# at the 200–300 kWh slab (typical Dhaka home without AC). With AC the effective
# rate climbs into the 10+ Tk range, so prefer tiered mode if you run AC.
DEFAULT_FLAT_RATE_TK_PER_KWH = 8.00
# Default shipped before TARIFF_VERSION existed; see from_dict().
OLD_DEFAULT_FLAT_RATE = 7.00

# Commercial & office (LT-E) flat energy rate, BERC June 2026. No slabs.
COMMERCIAL_RATE = 15.36
# Commercial time-of-use (LT-E), local time.
PEAK_RATE = 18.43
OFFPEAK_RATE = 13.82
PEAK_START_HOUR = 17
PEAK_END_HOUR = 23
# Used only where the time of use is unknown: the peak share of a full day.
PEAK_SHARE = (PEAK_END_HOUR - PEAK_START_HOUR) / 24.0
# Suggested "flat mode" rate per connection type, 5% VAT included.
DEFAULT_RATE_BY_CONNECTION = {
    "residential": DEFAULT_FLAT_RATE_TK_PER_KWH,
    "commercial": 16.13,
    # Round-the-clock average; only the House tab uses it for this type.
    "commercial-tou": 15.72,
}


@dataclass
class TariffConfig:
    # Default = flat: PC kWh * single rate. This is what Sir wants — PC-only cost,
    # no household interaction. The tiered mode is kept as an advanced option for
    # users who'd rather see the marginal cost based on which DPDC slab the whole
    # household's monthly total lands in.
    mode: str = "flat"
    flat_rate: float = DEFAULT_FLAT_RATE_TK_PER_KWH
    baseline_household_kwh: float = 250.0
    vat_pct: float = 5.0
    connection: str = "residential"   # "commercial" or "commercial-tou"

    def to_dict(self):
        return {
            "mode": self.mode,
            "flat_rate": self.flat_rate,
            "baseline_household_kwh": self.baseline_household_kwh,
            "vat_pct": self.vat_pct,
            "connection": self.connection,
            "tariff_version": TARIFF_VERSION,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TariffConfig":
        flat_rate = float(d.get("flat_rate", DEFAULT_FLAT_RATE_TK_PER_KWH))
        # A config saved before the June 2026 tariff that still holds the old
        # default moves to the new one. Any other rate was typed by the user.
        if "tariff_version" not in d and flat_rate == OLD_DEFAULT_FLAT_RATE:
            flat_rate = DEFAULT_FLAT_RATE_TK_PER_KWH
        return cls(
            mode=d.get("mode", "flat"),
            flat_rate=flat_rate,
            baseline_household_kwh=float(d.get("baseline_household_kwh", 250.0)),
            vat_pct=float(d.get("vat_pct", 5.0)),
            connection=d.get("connection", "residential"),
        )


def _slab_cost(kwh: float) -> float:
    """Cumulative cost of `kwh` units under residential slabs (energy only)."""
    if kwh <= LIFELINE_LIMIT_KWH:
        return max(kwh, 0.0) * LIFELINE_RATE
    cost = 0.0
    remaining = kwh
    prev = 0
    for upper, rate in RESIDENTIAL_SLABS:
        slab_width = upper - prev
        used = min(remaining, slab_width)
        if used <= 0:
            break
        cost += used * rate
        remaining -= used
        prev = upper
    return cost


def peak_seconds(start_ts: float, end_ts: float) -> float:
    """Seconds of [start_ts, end_ts] (epoch) that fall in local peak hours."""
    total = 0.0
    day = datetime.fromtimestamp(start_ts).replace(
        hour=0, minute=0, second=0, microsecond=0)
    while day.timestamp() < end_ts:
        lo = max(start_ts, day.replace(hour=PEAK_START_HOUR).timestamp())
        hi = min(end_ts, day.replace(hour=PEAK_END_HOUR).timestamp())
        total += max(0.0, hi - lo)
        day += timedelta(days=1)
    return total


def day_peak_kwh(day: dict) -> float:
    """Peak-hour kWh of a history entry. Entries saved before time-of-use
    support have no record of it, so they get the average share."""
    return day.get("peak_kwh", day.get("kwh", 0.0) * PEAK_SHARE)


def cost_for_pc(pc_kwh: float, cfg: TariffConfig,
                peak_kwh: float | None = None) -> float:
    """Tk cost for `pc_kwh` of PC-only consumption this month.

    `peak_kwh` is the part of `pc_kwh` used in peak hours; it matters only for
    commercial time-of-use connections.
    """
    if cfg.connection == "commercial-tou":
        peak = pc_kwh * PEAK_SHARE if peak_kwh is None else peak_kwh
        energy = peak * PEAK_RATE + (pc_kwh - peak) * OFFPEAK_RATE
        return energy * (1 + cfg.vat_pct / 100.0)
    if cfg.mode == "flat":
        return pc_kwh * cfg.flat_rate
    if cfg.connection == "commercial":
        return pc_kwh * COMMERCIAL_RATE * (1 + cfg.vat_pct / 100.0)
    # Tiered: marginal cost on top of baseline household usage
    base = cfg.baseline_household_kwh
    energy_only = _slab_cost(base + pc_kwh) - _slab_cost(base)
    return energy_only * (1 + cfg.vat_pct / 100.0)


def rate_at_kwh(pc_kwh: float, cfg: TariffConfig) -> float:
    """Effective Tk/kWh at the given consumption level."""
    if cfg.mode == "flat":
        return cfg.flat_rate
    # Numerical derivative over a tiny slice
    eps = 0.1
    return (cost_for_pc(pc_kwh + eps, cfg) - cost_for_pc(pc_kwh, cfg)) / eps


if __name__ == "__main__":
    flat = TariffConfig(mode="flat")
    print(f"Flat mode ({flat.flat_rate:.2f} Tk/kWh):")
    for k in (1, 10, 50, 100, 200):
        print(f"  {k:>4} kWh -> {cost_for_pc(k, flat):>8.2f} Tk")
    print()
    for base in (150, 250, 350, 450):
        tiered = TariffConfig(mode="tiered", baseline_household_kwh=base)
        print(f"Tiered mode (household baseline {base} kWh/month, +5% VAT):")
        for k in (1, 10, 30, 60, 100):
            print(f"  PC {k:>4} kWh -> {cost_for_pc(k, tiered):>8.2f} Tk "
                  f"(marginal {rate_at_kwh(k, tiered):>5.2f} Tk/unit)")
        print()
