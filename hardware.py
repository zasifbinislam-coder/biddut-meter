"""Detects installed hardware components on Windows and estimates their TDP.

The TDP table is curated from manufacturer specs. Anything not matched falls back
to a sensible default for its category.
"""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass, asdict
from typing import List, Dict, Any

import psutil

try:
    import wmi  # type: ignore
    _WMI = wmi.WMI()
except Exception:
    _WMI = None


# --- TDP lookup tables (Watts) -------------------------------------------------

CPU_TDP_TABLE = [
    # (substring, tdp_watts)
    # Intel desktop
    (r"i9-14\d{3}k", 125), (r"i9-13\d{3}k", 125), (r"i9-12\d{3}k", 125),
    (r"i9-11\d{3}k", 125), (r"i9-10\d{3}k", 125), (r"i9", 95),
    (r"i7-14\d{3}k", 125), (r"i7-13\d{3}k", 125), (r"i7-12\d{3}k", 125),
    (r"i7-\d{4,5}k", 95), (r"i7", 65),
    (r"i5-14\d{3}k", 125), (r"i5-13\d{3}k", 125), (r"i5-12\d{3}k", 125),
    (r"i5-\d{4,5}k", 95), (r"i5", 65),
    (r"i3-\d{4,5}k", 73), (r"i3", 58),
    # Intel mobile
    (r"i[3579].*hx", 55), (r"i[3579].*h", 45), (r"i[3579].*u", 15), (r"i[3579].*p", 28),
    # Intel low-end
    (r"pentium", 35), (r"celeron", 25), (r"atom", 10),
    # AMD desktop
    (r"ryzen 9 79\d{2}x3d", 120), (r"ryzen 9 79\d{2}x", 170), (r"ryzen 9 7\d{3}", 105),
    (r"ryzen 9 59\d{2}x", 105), (r"ryzen 9", 105),
    (r"ryzen 7 7800x3d", 120), (r"ryzen 7 7\d{3}x", 105), (r"ryzen 7 7\d{3}", 65),
    (r"ryzen 7 5800x", 105), (r"ryzen 7", 65),
    (r"ryzen 5 7\d{3}x", 105), (r"ryzen 5", 65),
    (r"ryzen 3", 65),
    # AMD mobile
    (r"ryzen.*hx", 55), (r"ryzen.*hs", 35), (r"ryzen.*h", 45), (r"ryzen.*u", 15),
    # Apple silicon won't be on Windows but defensive
    (r"apple m\d", 20),
]

GPU_TDP_TABLE = [
    # NVIDIA RTX 40
    (r"rtx 4090", 450), (r"rtx 4080 super", 320), (r"rtx 4080", 320),
    (r"rtx 4070 ti super", 285), (r"rtx 4070 ti", 285), (r"rtx 4070 super", 220),
    (r"rtx 4070", 200), (r"rtx 4060 ti", 160), (r"rtx 4060", 115),
    (r"rtx 4050", 115),
    # NVIDIA RTX 30
    (r"rtx 3090 ti", 450), (r"rtx 3090", 350), (r"rtx 3080 ti", 350), (r"rtx 3080", 320),
    (r"rtx 3070 ti", 290), (r"rtx 3070", 220), (r"rtx 3060 ti", 200), (r"rtx 3060", 170),
    (r"rtx 3050", 130),
    # NVIDIA RTX 20
    (r"rtx 2080 ti", 250), (r"rtx 2080", 215), (r"rtx 2070", 175), (r"rtx 2060", 160),
    # NVIDIA GTX
    (r"gtx 1080 ti", 250), (r"gtx 1080", 180), (r"gtx 1070 ti", 180), (r"gtx 1070", 150),
    (r"gtx 1660 ti", 120), (r"gtx 1660 super", 125), (r"gtx 1660", 120),
    (r"gtx 1650", 75), (r"gtx 1060", 120), (r"gtx 1050 ti", 75), (r"gtx 1050", 75),
    (r"gtx 980 ti", 250), (r"gtx 980", 165), (r"gtx 970", 145), (r"gtx 960", 120),
    # AMD RDNA3
    (r"rx 7900 xtx", 355), (r"rx 7900 xt", 315), (r"rx 7800 xt", 263),
    (r"rx 7700 xt", 245), (r"rx 7600", 165),
    # AMD RDNA2
    (r"rx 6950 xt", 335), (r"rx 6900 xt", 300), (r"rx 6800 xt", 300), (r"rx 6800", 250),
    (r"rx 6700 xt", 230), (r"rx 6700", 175), (r"rx 6600 xt", 160), (r"rx 6600", 132),
    (r"rx 6500 xt", 107), (r"rx 6400", 53),
    # AMD RDNA1
    (r"rx 5700 xt", 225), (r"rx 5700", 180), (r"rx 5600 xt", 160), (r"rx 5500 xt", 130),
    # Older
    (r"rx 590", 225), (r"rx 580", 185), (r"rx 570", 150), (r"rx 560", 80),
    # Integrated graphics (very low draw, treated separately)
    (r"intel.* uhd|intel.* iris|intel.* hd graphics", 15),
    (r"amd radeon graphics|radeon\(tm\) vega|radeon graphics", 15),
    (r"microsoft basic display|microsoft remote", 5),
]


def _match_tdp(name: str, table) -> int | None:
    n = name.lower()
    for pat, watts in table:
        if re.search(pat, n):
            return watts
    return None


# --- Data classes --------------------------------------------------------------

@dataclass
class Component:
    kind: str        # cpu, gpu, ram, storage, motherboard, monitor, fans
    name: str
    tdp_watts: float
    idle_watts: float  # baseline draw when idle
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --- Detection -----------------------------------------------------------------

def detect_cpu() -> Component:
    name = "Unknown CPU"
    cores = psutil.cpu_count(logical=False) or 0
    threads = psutil.cpu_count(logical=True) or 0
    if _WMI:
        try:
            cpus = _WMI.Win32_Processor()
            if cpus:
                name = cpus[0].Name.strip()
        except Exception:
            pass
    tdp = _match_tdp(name, CPU_TDP_TABLE) or 65
    idle = max(5, tdp * 0.10)  # ~10% of TDP at idle
    return Component(
        kind="cpu",
        name=name,
        tdp_watts=tdp,
        idle_watts=idle,
        detail=f"{cores} cores / {threads} threads",
    )


def detect_gpus() -> List[Component]:
    gpus: List[Component] = []
    if _WMI:
        try:
            for g in _WMI.Win32_VideoController():
                name = (g.Name or "Unknown GPU").strip()
                tdp = _match_tdp(name, GPU_TDP_TABLE) or 75
                # Integrated GPUs draw via CPU package — keep their idle very low
                integrated = bool(re.search(
                    r"intel.* (uhd|iris|hd graphics)|amd radeon graphics|radeon\(tm\) vega",
                    name.lower()))
                idle = 3 if integrated else max(8, tdp * 0.12)
                gpus.append(Component(
                    kind="gpu",
                    name=name,
                    tdp_watts=tdp,
                    idle_watts=idle,
                    detail="integrated" if integrated else "discrete",
                ))
        except Exception:
            pass
    if not gpus:
        gpus.append(Component(kind="gpu", name="Unknown GPU", tdp_watts=75, idle_watts=10))
    return gpus


def detect_ram() -> Component:
    total_gb = round(psutil.virtual_memory().total / (1024**3))
    sticks = 2
    if _WMI:
        try:
            mods = _WMI.Win32_PhysicalMemory()
            sticks = len(mods) or 2
        except Exception:
            pass
    watts = max(3, sticks * 3)  # ~3W per DIMM
    return Component(
        kind="ram",
        name=f"{total_gb} GB RAM",
        tdp_watts=watts,
        idle_watts=watts * 0.7,
        detail=f"{sticks} stick(s)",
    )


def detect_storage() -> List[Component]:
    items: List[Component] = []
    if _WMI:
        try:
            for d in _WMI.Win32_DiskDrive():
                name = (d.Model or "Unknown Drive").strip()
                interface = (d.InterfaceType or "").lower()
                size_gb = round(int(d.Size or 0) / (1024**3)) if d.Size else 0
                # Detect type
                lname = name.lower()
                if "nvme" in lname or "nvme" in interface:
                    watts, kind_detail = 5.5, "NVMe SSD"
                elif "ssd" in lname:
                    watts, kind_detail = 3.0, "SATA SSD"
                else:
                    watts, kind_detail = 6.5, "HDD"
                items.append(Component(
                    kind="storage",
                    name=name,
                    tdp_watts=watts,
                    idle_watts=watts * 0.5,
                    detail=f"{kind_detail}, {size_gb} GB" if size_gb else kind_detail,
                ))
        except Exception:
            pass
    if not items:
        items.append(Component(
            kind="storage", name="Internal storage", tdp_watts=5, idle_watts=2.5,
            detail="estimated"))
    return items


def detect_monitors() -> List[Component]:
    items: List[Component] = []
    if _WMI:
        try:
            w2 = wmi.WMI(namespace="root\\wmi")
            mons = w2.WmiMonitorBasicDisplayParams()
            for i, m in enumerate(mons):
                width_cm = getattr(m, "MaxHorizontalImageSize", 0) or 0
                height_cm = getattr(m, "MaxVerticalImageSize", 0) or 0
                # Diagonal in inches
                diag_in = ((width_cm**2 + height_cm**2) ** 0.5) / 2.54 if width_cm else 24
                if diag_in >= 32:
                    watts = 45
                elif diag_in >= 27:
                    watts = 35
                elif diag_in >= 24:
                    watts = 25
                else:
                    watts = 18
                items.append(Component(
                    kind="monitor",
                    name=f"Monitor {i+1}",
                    tdp_watts=watts,
                    idle_watts=watts * 0.85,
                    detail=f"~{round(diag_in)}\"",
                ))
        except Exception:
            pass
    if not items:
        items.append(Component(
            kind="monitor", name="Display", tdp_watts=25, idle_watts=21,
            detail="estimated"))
    return items


def detect_motherboard_and_fans() -> List[Component]:
    # Motherboard chipset + VRMs + USB controllers etc.
    mobo = Component(kind="motherboard", name="Motherboard + chipset",
                     tdp_watts=30, idle_watts=20, detail="estimated")
    # Case fans + CPU fan
    fans = Component(kind="fans", name="Case + CPU fans",
                     tdp_watts=10, idle_watts=6, detail="~5 fans estimated")
    return [mobo, fans]


def _sysctl(name: str) -> str:
    try:
        return subprocess.run(["/usr/sbin/sysctl", "-n", name], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def detect_mac() -> List[Component]:
    """Rough estimate for Apple hardware. macOS gives no power reading without root.

    A battery means a MacBook with its own display; otherwise assume a desktop
    Mac with an external monitor.
    """
    cpu = _sysctl("machdep.cpu.brand_string") or "Apple Mac"
    ram_gb = round(psutil.virtual_memory().total / (1024**3))
    laptop = psutil.sensors_battery() is not None
    screen = (8, 4) if laptop else (25, 21)
    rows = [
        ("cpu", cpu, 20, 2, f"{psutil.cpu_count()} cores, estimated"),
        ("gpu", "Integrated GPU", 10, 0.5, "estimated"),
        ("ram", f"{ram_gb} GB RAM", 3, 2, "estimated"),
        ("storage", "Internal SSD", 3, 0.5, "estimated"),
        ("motherboard", "Logic board + fans", 6, 3, "estimated"),
        ("monitor", "Built-in display" if laptop else "External monitor",
         screen[0], screen[1], "estimated"),
    ]
    return [Component(kind=k, name=n, tdp_watts=t, idle_watts=i, detail=d)
            for k, n, t, i, d in rows]


def detect_all() -> List[Component]:
    if sys.platform == "darwin":
        return detect_mac()
    items: List[Component] = []
    items.append(detect_cpu())
    items.extend(detect_gpus())
    items.append(detect_ram())
    items.extend(detect_storage())
    items.extend(detect_motherboard_and_fans())
    items.extend(detect_monitors())
    return items


if __name__ == "__main__":
    for c in detect_all():
        print(f"[{c.kind:10}] {c.name:<45} TDP={c.tdp_watts:>5}W  idle={c.idle_watts:>5.1f}W  ({c.detail})")
