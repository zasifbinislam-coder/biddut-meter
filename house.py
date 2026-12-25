"""House-wide electricity cost calculator.

Lets the user enter their household appliances (fans, lights, TV, fridge, AC,
PC, etc.) with count + hours/day and see the projected daily + monthly cost
using the same Tk/kWh rate set in the PSU wizard.

Defaults are calibrated for typical Bangladesh households (DPDC residential).
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Dict


def _user_dir() -> Path:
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


HOUSE_FILE = _user_dir() / "house.json"


# Common appliance presets. Wattage values are average operating draw for
# typical models sold in Bangladesh. User can override the wattage in the UI.
APPLIANCE_PRESETS: Dict[str, int] = {
    # Cooling — fans
    "Ceiling fan":                     75,
    "Pedestal / standing fan":         60,
    "Table fan":                       50,
    "Exhaust fan":                     35,
    # Cooling — AC (split-type, average operating draw, not peak)
    "AC 1.0 Ton (inverter)":           800,
    "AC 1.0 Ton (non-inverter)":      1100,
    "AC 1.5 Ton (inverter)":          1200,
    "AC 1.5 Ton (non-inverter)":      1600,
    "AC 2.0 Ton (inverter)":          1600,
    "AC 2.0 Ton (non-inverter)":      2200,
    # Lighting
    "LED bulb 9 W":                    9,
    "LED bulb 12 W":                   12,
    "LED bulb 15 W":                   15,
    "LED bulb 20 W":                   20,
    "CFL bulb":                        23,
    "Tube light (LED 18W)":            18,
    "Tube light (fluorescent 40W)":    40,
    "Incandescent bulb 60 W":          60,
    "Incandescent bulb 100 W":         100,
    # Refrigeration (compressor duty-cycle averaged)
    "Refrigerator (small, < 250 L)":   55,
    "Refrigerator (medium, 250-400 L)": 80,
    "Refrigerator (large, > 400 L)":   120,
    "Deep freezer":                    150,
    # TV / entertainment
    "Smart TV 32\"":                    50,
    "Smart TV 40\"":                    70,
    "Smart TV 43\"":                    80,
    "Smart TV 50\"":                    100,
    "Smart TV 55\"":                    120,
    "Smart TV 65\"":                    150,
    "Set-top box":                     20,
    "Sound system / home theatre":     50,
    # Kitchen
    "Microwave":                       1000,
    "Rice cooker":                     700,
    "Electric kettle":                 1500,
    "Toaster":                         800,
    "Blender":                         350,
    "Electric oven":                   1500,
    # Laundry / bath
    "Washing machine (top load)":      450,
    "Washing machine (front load)":    700,
    "Electric iron":                   1100,
    "Hair dryer":                      1500,
    "Geyser / water heater":           2000,
    # Pumps / utilities
    "Water pump 0.5 HP":               375,
    "Water pump 1.0 HP":               750,
    "Air cooler":                      200,
    # IT / electronics
    "Wi-Fi router":                    10,
    "Phone charger":                   5,
    "Laptop":                          60,
    "Desktop PC (full system)":        250,
    "Printer (idle)":                  10,
    "Printer (printing)":              350,
    # Misc
    "Electric heater":                 2000,
    "Sewing machine":                  100,
    "Vacuum cleaner":                  1400,
    "Custom":                          100,
}


def preset_names() -> List[str]:
    return list(APPLIANCE_PRESETS.keys())


def preset_watts(name: str) -> int:
    return APPLIANCE_PRESETS.get(name, 100)


@dataclass
class HouseAppliance:
    name: str = "Ceiling fan"
    watts: int = 75
    qty: int = 1
    hours_per_day: float = 6.0

    def daily_kwh(self) -> float:
        return self.watts * self.qty * self.hours_per_day / 1000.0

    def monthly_kwh(self) -> float:
        return self.daily_kwh() * 30.0


@dataclass
class HouseConfig:
    appliances: List[HouseAppliance] = field(default_factory=list)

    def total_daily_kwh(self) -> float:
        return sum(a.daily_kwh() for a in self.appliances)

    def total_monthly_kwh(self) -> float:
        return self.total_daily_kwh() * 30.0

    def to_dict(self) -> dict:
        return {"appliances": [asdict(a) for a in self.appliances]}

    @classmethod
    def from_dict(cls, d: dict) -> "HouseConfig":
        items = d.get("appliances", [])
        appliances = []
        for raw in items:
            try:
                appliances.append(HouseAppliance(
                    name=str(raw.get("name", "Custom")),
                    watts=int(raw.get("watts", 100)),
                    qty=int(raw.get("qty", 1)),
                    hours_per_day=float(raw.get("hours_per_day", 6.0)),
                ))
            except Exception:
                continue
        return cls(appliances=appliances)

    @classmethod
    def load(cls) -> "HouseConfig":
        if HOUSE_FILE.exists():
            try:
                return cls.from_dict(json.loads(HOUSE_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass
        # Seed with a sensible starter set matching Sir's described home
        cfg = cls(appliances=[
            HouseAppliance("Ceiling fan",                75, 4, 20),
            HouseAppliance("LED bulb 12 W",              12, 5, 6),
            HouseAppliance("Smart TV 40\"",               70, 1, 6),
            HouseAppliance("Refrigerator (medium, 250-400 L)", 80, 1, 24),
            HouseAppliance("Desktop PC (full system)",   100, 1, 8),
            HouseAppliance("Wi-Fi router",                10, 1, 24),
        ])
        cfg.save()
        return cfg

    def save(self) -> None:
        tmp = HOUSE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, HOUSE_FILE)


if __name__ == "__main__":
    cfg = HouseConfig.load()
    print(f"Loaded {len(cfg.appliances)} appliances")
    for a in cfg.appliances:
        print(f"  {a.name:<40} {a.watts:>5}W × {a.qty} × {a.hours_per_day}h = "
              f"{a.daily_kwh():.3f} kWh/day")
    print(f"\nDaily total : {cfg.total_daily_kwh():.3f} kWh")
    print(f"Monthly est : {cfg.total_monthly_kwh():.2f} kWh")
    print(f"At 8 Tk/kWh : Tk {cfg.total_daily_kwh()*8:.2f}/day, "
          f"Tk {cfg.total_monthly_kwh()*8:.0f}/month")
