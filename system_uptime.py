"""Find the timestamp of when the PC was last *actually* turned on.

On Windows 10/11 the default 'Shut Down' is a hybrid hibernate (Fast Startup).
After power-on, GetTickCount64 — and therefore psutil.boot_time() — continues
from before the shutdown, so the reported 'boot time' can be hours or days
older than when the user actually pressed power.

The same problem applies to sleep/wake: the kernel tick counter doesn't reset.

We work around it by checking the Windows event log for the most recent
'system resumed' event (Microsoft-Windows-Power-Troubleshooter, Event ID 1).
That event fires on every wake from S3 / S4 / Fast Startup. Take the more
recent of:
  - psutil.boot_time()
  - the latest resume event timestamp
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Optional

import psutil


_CACHED: dict = {"ts": 0.0, "checked_at": 0.0}
_CACHE_TTL_S = 60.0  # event log query is mildly expensive; cache it


def _query_last_resume_event() -> Optional[float]:
    """Returns epoch seconds of the most recent Power-Troubleshooter resume event,
    or None if not available."""
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # /rd:true => reverse order (newest first), /c:1 => only one result
        proc = subprocess.run(
            [
                "wevtutil", "qe", "System",
                '/q:*[System[Provider[@Name="Microsoft-Windows-Power-Troubleshooter"] '
                'and (EventID=1)]]',
                "/c:1", "/rd:true", "/f:xml",
            ],
            capture_output=True, text=True, timeout=6,
            creationflags=creationflags,
        )
        if not proc.stdout:
            return None
        m = re.search(r'<TimeCreated\s+SystemTime=[\'"]([^\'"]+)[\'"]', proc.stdout)
        if not m:
            return None
        iso = m.group(1)
        # The event-log timestamps are UTC ISO-8601 with a Z or +00:00 suffix
        if iso.endswith("Z"):
            iso = iso[:-1] + "+00:00"
        # Trim sub-second precision to microseconds (Python's fromisoformat
        # accepts up to 6 digits; event log often has 7)
        m2 = re.match(r"(.*\.\d{1,6})\d*([+\-Z].*)", iso)
        if m2:
            iso = m2.group(1) + m2.group(2)
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def _parse_waketime(text: str) -> Optional[float]:
    """Read `sysctl kern.waketime`. Zero means the Mac hasn't slept since boot."""
    m = re.search(r"sec = (\d+)", text)
    return float(m.group(1)) or None if m else None


def _query_last_mac_wake() -> Optional[float]:
    try:
        proc = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.waketime"],
                              capture_output=True, text=True, timeout=6)
        return _parse_waketime(proc.stdout)
    except Exception:
        return None


def last_session_start() -> float:
    """Best estimate of when the PC was actually turned on this session.

    Returns epoch seconds. Falls back to psutil.boot_time() if the event-log
    query fails for any reason.
    """
    now = time.time()
    if now - _CACHED["checked_at"] < _CACHE_TTL_S and _CACHED["ts"] > 0:
        return _CACHED["ts"]

    boot = float(psutil.boot_time())
    resume = (_query_last_mac_wake() if sys.platform == "darwin"
              else _query_last_resume_event())
    if resume is not None:
        # Take whichever is more recent. Resume events happen every wake from
        # sleep / hibernate / Fast Startup, so this naturally picks the right
        # "session start" timestamp.
        ts = max(boot, resume)
    else:
        ts = boot

    # Sanity guard: never return a value in the future
    if ts > now:
        ts = boot

    _CACHED["ts"] = ts
    _CACHED["checked_at"] = now
    return ts


def session_uptime_s() -> float:
    return max(0.0, time.time() - last_session_start())


if __name__ == "__main__":
    boot = psutil.boot_time()
    resume = _query_last_resume_event()
    session = last_session_start()
    now = time.time()
    print(f"psutil.boot_time : {datetime.fromtimestamp(boot)} "
          f"({(now-boot)/3600:.2f} h ago)")
    if resume:
        print(f"Last resume event: {datetime.fromtimestamp(resume)} "
              f"({(now-resume)/3600:.2f} h ago)")
    else:
        print("Last resume event: (none found)")
    print(f"Effective session start: {datetime.fromtimestamp(session)} "
          f"({(now-session)/3600:.2f} h ago)")
