"""Real-time wattage estimation for the whole PC.

Strategy:
  - CPU: TDP scaled by current utilization (with idle floor)
  - GPU: live power draw from NVIDIA NVML if available, else TDP * estimated load
  - RAM / storage / motherboard / fans / monitor: idle-to-tdp scaled by overall load
  - PSU efficiency: ~85% (we multiply by 1/eff for wall-plug draw)
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import List, Optional

import psutil

from hardware import Component, detect_all

# Try LibreHardwareMonitor for real CPU/GPU package power (requires admin for CPU)
try:
    import sensors as _lhm  # type: ignore
    _LHM_READY = _lhm.is_ready()
except Exception:
    _lhm = None
    _LHM_READY = False

# Try NVIDIA NVML for live GPU power
_NVML_READY = False
_NVML_HANDLES = []
try:
    import pynvml  # type: ignore
    pynvml.nvmlInit()
    _NVML_READY = True
    for i in range(pynvml.nvmlDeviceGetCount()):
        _NVML_HANDLES.append(pynvml.nvmlDeviceGetHandleByIndex(i))
except Exception:
    _NVML_READY = False


PSU_EFFICIENCY_DEFAULT = 0.85

# 80+ certification efficiency at ~50% load (the most common operating point).
# Used by the first-run wizard to translate a rating into an efficiency factor.
PSU_RATING_EFFICIENCY = {
    "white":    0.82,
    "bronze":   0.85,
    "silver":   0.88,
    "gold":     0.90,
    "platinum": 0.92,
    "titanium": 0.94,
    "unknown":  0.85,
}


@dataclass
class PowerSnapshot:
    timestamp: float
    cpu_watts: float
    gpu_watts: float
    other_watts: float
    total_watts: float        # at the wall (post PSU efficiency)
    cpu_util: float
    gpu_util: float
    components: List[Component]

    def breakdown_str(self) -> str:
        return (f"CPU {self.cpu_watts:.0f}W · GPU {self.gpu_watts:.0f}W · "
                f"Others {self.other_watts:.0f}W = {self.total_watts:.0f}W")


class PowerMeter:
    """Polls the system and produces PowerSnapshot objects."""

    def __init__(self, components: Optional[List[Component]] = None,
                 psu_efficiency: float = PSU_EFFICIENCY_DEFAULT):
        self.components: List[Component] = components or detect_all()
        self.psu_efficiency: float = max(0.50, min(0.99, psu_efficiency))
        # Prime the CPU percent counter so the first call returns useful data
        psutil.cpu_percent(interval=None)

    def set_psu_efficiency(self, value: float) -> None:
        self.psu_efficiency = max(0.50, min(0.99, value))

    # --- component helpers ---------------------------------------------------

    def _cpu_components(self) -> List[Component]:
        return [c for c in self.components if c.kind == "cpu"]

    def _gpu_components(self) -> List[Component]:
        return [c for c in self.components if c.kind == "gpu"]

    def _other_components(self) -> List[Component]:
        return [c for c in self.components if c.kind not in ("cpu", "gpu")]

    # --- live readings -------------------------------------------------------

    def _read_cpu_watts(self) -> tuple[float, float]:
        util = psutil.cpu_percent(interval=None) / 100.0
        # Prefer LHM's real package power (RAPL) if it returns a non-zero value.
        # Zero usually means LHM lacks admin to read MSRs -> fall back to estimate.
        if _LHM_READY:
            try:
                pkg = _lhm.cpu_package_power_w()
                if pkg is not None and pkg > 1.0:
                    return pkg, util * 100.0
            except Exception:
                pass
        total = 0.0
        for c in self._cpu_components():
            total += c.idle_watts + (c.tdp_watts - c.idle_watts) * util
        return total, util * 100.0

    def _read_gpu_watts(self) -> tuple[float, float]:
        # Try LHM first (works for NVIDIA + AMD + Intel)
        if _LHM_READY:
            try:
                p = _lhm.gpu_power_w()
                if p is not None and p > 0:
                    # Also fetch utilisation from NVML if available, else estimate
                    util = 0.0
                    if _NVML_READY and _NVML_HANDLES:
                        try:
                            u_total = 0
                            for h in _NVML_HANDLES:
                                u = pynvml.nvmlDeviceGetUtilizationRates(h)
                                u_total += u.gpu
                            util = u_total / max(1, len(_NVML_HANDLES))
                        except Exception:
                            pass
                    return p, util
            except Exception:
                pass
        # Try NVML — most accurate when available
        if _NVML_READY and _NVML_HANDLES:
            watts_total = 0.0
            util_total = 0.0
            for h in _NVML_HANDLES:
                try:
                    mw = pynvml.nvmlDeviceGetPowerUsage(h)  # milliwatts
                    watts_total += mw / 1000.0
                except Exception:
                    pass
                try:
                    u = pynvml.nvmlDeviceGetUtilizationRates(h)
                    util_total += u.gpu
                except Exception:
                    pass
            # Add idle for any non-NVIDIA GPUs (integrated, etc.)
            non_nv = [c for c in self._gpu_components()
                      if "nvidia" not in c.name.lower() and "geforce" not in c.name.lower()]
            for c in non_nv:
                watts_total += c.idle_watts
            if watts_total > 0:
                avg_util = util_total / max(1, len(_NVML_HANDLES))
                return watts_total, avg_util
        # Fallback estimation: assume GPU tracks CPU activity somewhat for desktop use
        cpu_util = psutil.cpu_percent(interval=None) / 100.0
        gpu_load = min(0.30 + cpu_util * 0.4, 1.0)  # rough proxy
        total = 0.0
        for c in self._gpu_components():
            total += c.idle_watts + (c.tdp_watts - c.idle_watts) * gpu_load
        return total, gpu_load * 100.0

    def _read_other_watts(self) -> float:
        # Disk activity influences storage draw, but the swing is tiny.
        # Just sum idle for steady components; bump slightly under load.
        cpu_util = psutil.cpu_percent(interval=None) / 100.0
        total = 0.0
        for c in self._other_components():
            # Slight scaling so the breakdown isn't suspiciously flat
            total += c.idle_watts + (c.tdp_watts - c.idle_watts) * (cpu_util * 0.3)
        return total

    # --- public --------------------------------------------------------------

    def snapshot(self) -> PowerSnapshot:
        cpu_w, cpu_u = self._read_cpu_watts()
        gpu_w, gpu_u = self._read_gpu_watts()
        other_w = self._read_other_watts()
        component_total = cpu_w + gpu_w + other_w
        wall = component_total / self.psu_efficiency
        return PowerSnapshot(
            timestamp=time.time(),
            cpu_watts=cpu_w,
            gpu_watts=gpu_w,
            other_watts=other_w,
            total_watts=wall,
            cpu_util=cpu_u,
            gpu_util=gpu_u,
            components=self.components,
        )


if __name__ == "__main__":
    pm = PowerMeter()
    print(f"LHM sensors:         {'enabled' if _LHM_READY else 'disabled'}")
    print(f"NVML live GPU power: {'enabled' if _NVML_READY else 'fallback'}")
    print(f"Components detected: {len(pm.components)}")
    for _ in range(3):
        time.sleep(1)
        s = pm.snapshot()
        print(s.breakdown_str(),
              f"  (CPU {s.cpu_util:.0f}%  GPU {s.gpu_util:.0f}%)")
