"""Hardware sensor reader via LibreHardwareMonitorLib.

Loads the LHM .NET assembly through pythonnet and exposes a tiny Python API
to fetch live values for CPU package power, CPU temperature, etc.

Notes:
  - Reading CPU MSRs (RAPL — real package power) typically requires admin.
    Without admin, CPU power sensors may return None and we fall back to the
    TDP × utilisation estimate from power.py.
  - This module is best-effort: if anything fails (missing DLL, pythonnet not
    installed, admin denied), it logs and exposes is_ready() == False.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional, List


def _resolve_lib_dir() -> Path:
    """Find the lib/ directory in both dev mode and frozen-exe mode."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).parent
    return base / "lib"


_LIB_DIR = _resolve_lib_dir()
_DLL = _LIB_DIR / "LibreHardwareMonitorLib.dll"

_READY = False
_ERROR: Optional[str] = None
_computer = None
_HardwareType = None
_SensorType = None


def _try_init() -> None:
    """One-time init. Safe to call multiple times."""
    global _READY, _ERROR, _computer, _HardwareType, _SensorType
    if _READY or _ERROR:
        return
    try:
        if not _DLL.exists():
            raise FileNotFoundError(f"DLL not found: {_DLL}")
        # Make sure runtime dependencies in /lib are resolvable
        if str(_LIB_DIR) not in sys.path:
            sys.path.insert(0, str(_LIB_DIR))
        import clr  # type: ignore  # pythonnet
        clr.AddReference(str(_DLL))
        # pylint: disable=import-error
        from LibreHardwareMonitor.Hardware import Computer, HardwareType, SensorType  # type: ignore
        _HardwareType = HardwareType
        _SensorType = SensorType
        c = Computer()
        c.IsCpuEnabled = True
        c.IsGpuEnabled = True
        c.IsMotherboardEnabled = True
        c.IsMemoryEnabled = True
        c.IsStorageEnabled = True
        c.IsControllerEnabled = True
        c.Open()
        _computer = c
        _READY = True
    except Exception as e:  # pragma: no cover
        _ERROR = f"{type(e).__name__}: {e}"


def is_ready() -> bool:
    _try_init()
    return _READY


def error() -> Optional[str]:
    _try_init()
    return _ERROR


def _update_all() -> None:
    if not _READY:
        return
    for hw in _computer.Hardware:
        hw.Update()
        for sub in hw.SubHardware:
            sub.Update()


def list_sensors() -> List[dict]:
    """Diagnostic: list all hardware + sensor values."""
    _try_init()
    if not _READY:
        return []
    _update_all()
    out: List[dict] = []
    for hw in _computer.Hardware:
        for s in hw.Sensors:
            out.append({
                "hardware": str(hw.Name),
                "hardware_type": str(hw.HardwareType),
                "sensor": str(s.Name),
                "sensor_type": str(s.SensorType),
                "value": float(s.Value) if s.Value is not None else None,
            })
        for sub in hw.SubHardware:
            for s in sub.Sensors:
                out.append({
                    "hardware": f"{hw.Name} / {sub.Name}",
                    "hardware_type": str(hw.HardwareType),
                    "sensor": str(s.Name),
                    "sensor_type": str(s.SensorType),
                    "value": float(s.Value) if s.Value is not None else None,
                })
    return out


def cpu_package_power_w() -> Optional[float]:
    """Read live CPU package power in Watts, or None if unavailable.

    Tries 'Package' power sensor first, falls back to summing 'CPU Cores'.
    """
    _try_init()
    if not _READY:
        return None
    _update_all()
    pkg = None
    cores = None
    for hw in _computer.Hardware:
        if hw.HardwareType != _HardwareType.Cpu:
            continue
        for s in hw.Sensors:
            if s.SensorType != _SensorType.Power or s.Value is None:
                continue
            name = str(s.Name).lower()
            if "package" in name:
                pkg = float(s.Value)
            elif "cpu cores" in name or name == "cores":
                cores = float(s.Value)
    if pkg is not None:
        return pkg
    if cores is not None:
        return cores
    return None


def gpu_power_w() -> Optional[float]:
    """Sum power across GPU hardware (NVIDIA + AMD + Intel)."""
    _try_init()
    if not _READY:
        return None
    _update_all()
    total = 0.0
    seen = False
    for hw in _computer.Hardware:
        if hw.HardwareType not in (_HardwareType.GpuNvidia,
                                    _HardwareType.GpuAmd,
                                    _HardwareType.GpuIntel):
            continue
        for s in hw.Sensors:
            if s.SensorType == _SensorType.Power and s.Value is not None:
                # Prefer 'Package' or 'Total' power sensor
                name = str(s.Name).lower()
                if "package" in name or "total" in name or "gpu power" in name:
                    total += float(s.Value)
                    seen = True
                    break
        else:
            # No package sensor — try any Power sensor on this GPU
            for s in hw.Sensors:
                if s.SensorType == _SensorType.Power and s.Value is not None:
                    total += float(s.Value)
                    seen = True
                    break
    return total if seen else None


def shutdown() -> None:
    global _computer, _READY
    try:
        if _computer is not None:
            _computer.Close()
    except Exception:
        pass
    _computer = None
    _READY = False


if __name__ == "__main__":
    if not is_ready():
        print(f"LHM not ready: {error()}")
        sys.exit(1)
    print("LHM ready. Listing power sensors...")
    for s in list_sensors():
        if "Power" in s["sensor_type"]:
            v = f"{s['value']:.2f} W" if s["value"] is not None else "n/a"
            print(f"  [{s['hardware_type']:>12}] {s['hardware']:>35}  {s['sensor']:<25} = {v}")
    print()
    print(f"CPU package power: {cpu_package_power_w()}")
    print(f"GPU power:         {gpu_power_w()}")
