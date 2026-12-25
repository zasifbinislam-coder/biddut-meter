"""Checks the macOS-specific behaviour. Run on a Mac."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["HOME"] = tempfile.mkdtemp()
os.environ.pop("LOCALAPPDATA", None)
os.environ.pop("APPDATA", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psutil

import house
import system_uptime
import tracker
from hardware import detect_all

support = Path(os.environ["HOME"]) / "Library" / "Application Support" / "BiddutMeter"
assert tracker.CONFIG_FILE.parent == support, tracker.CONFIG_FILE
assert house.HOUSE_FILE.parent == support, house.HOUSE_FILE

parts = detect_all()
cpu = next(c for c in parts if c.kind == "cpu")
assert cpu.name.startswith("Apple"), cpu.name
peak = sum(c.tdp_watts for c in parts)
idle = sum(c.idle_watts for c in parts)
assert 5 <= idle < peak <= 80, (idle, peak)   # a laptop, not a desktop tower

# A wake from sleep, not the old boot, starts the session
start = system_uptime.last_session_start()
assert psutil.boot_time() <= start <= time.time()
assert system_uptime._parse_waketime("{ sec = 1798225084, usec = 516511 } Sat Dec 26") == 1798225084.0
assert system_uptime._parse_waketime("{ sec = 0, usec = 0 } Thu Jan  1") is None
print("mac test passed")
