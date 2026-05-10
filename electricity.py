"""DPDC residential electricity tariff calculator (Bangladesh).

Tariff used: DPDC LT-A "Residential Domestic" schedule effective Feb 2024.
This is the schedule that applies to ordinary household connections in Dhaka,
NOT commercial / factory / agricultural tariff.

DPDC slabs are *cumulative* — only the units that fall into a higher slab are
billed at that slab's rate. The slab a household lands in depends on its TOTAL
monthly consumption, so the PC's cost is the *marginal* cost on top of the rest
of the home's usage.

  Slab            Tk/kWh
  0 - 75          4.63
  76 - 200        6.30
  201 - 300       6.62
  301 - 400       6.99
  401 - 600       10.96
  > 600           12.63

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
    a single number. Default flat rate (~7.00 Tk) matches typical Dhaka
    residential effective rates including VAT.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List


# DPDC residential (LT-A) slab tariff in Tk/kWh, effective Feb 2024.
# Energy charge only — VAT applied on top in cost_for_pc().
RESIDENTIAL_SLABS: List[tuple[int, float]] = [
    # (upper_bound_kwh, rate_tk_per_kwh)
    (75,    4.63),
    (200,   6.30),
    (300,   6.62),
    (400,   6.99),
    (600,  10.96),
    (10**9, 12.63),
]

# Default flat rate ~ effective residential rate including VAT for a household
# at the 200–400 kWh slab (typical Dhaka home without AC). With AC the effective
# rate climbs into the 10+ Tk range, so prefer tiered mode if you run AC.
DEFAULT_FLAT_RATE_TK_PER_KWH = 7.00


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

    def to_dict(self):
        return {
            "mode": self.mode,
            "flat_rate": self.flat_rate,
            "baseline_household_kwh": self.baseline_household_kwh,
            "vat_pct": self.vat_pct,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TariffConfig":
        return cls(
            mode=d.get("mode", "flat"),
            flat_rate=float(d.get("flat_rate", DEFAULT_FLAT_RATE_TK_PER_KWH)),
            baseline_household_kwh=float(d.get("baseline_household_kwh", 250.0)),
            vat_pct=float(d.get("vat_pct", 5.0)),
        )


def _slab_cost(kwh: float) -> float:
    """Cumulative cost of `kwh` units under residential slabs (energy only)."""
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


def cost_for_pc(pc_kwh: float, cfg: TariffConfig) -> float:
    """Tk cost for `pc_kwh` of PC-only consumption this month."""
    if cfg.mode == "flat":
        return pc_kwh * cfg.flat_rate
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
