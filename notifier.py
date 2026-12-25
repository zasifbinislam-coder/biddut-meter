"""Windows toast notifications for budget breaches."""
from __future__ import annotations

import subprocess
import sys


try:
    from branding import APP_NAME
except Exception:
    APP_NAME = "Biddut Meter"


def notify(title: str, message: str) -> None:
    """Best-effort toast. Falls back to console if no notification system."""
    if sys.platform == "darwin":
        # Text goes in as arguments, so it is never read as AppleScript
        script = ('on run argv\n display notification (item 2 of argv) '
                  'with title (item 1 of argv)\nend run')
        try:
            subprocess.run(["/usr/bin/osascript", "-e", script, title, message],
                           capture_output=True, timeout=10, check=True)
            return
        except Exception:
            pass
    try:
        from plyer import notification  # type: ignore
        notification.notify(
            title=title,
            message=message,
            app_name=APP_NAME,
            timeout=10,
        )
        return
    except Exception:
        pass
    print(f"\a[{title}] {message}", file=sys.stderr)


def budget_breach(current_tk: float, budget_tk: float) -> None:
    over = current_tk - budget_tk
    title = f"{APP_NAME} — Limit Cross Hoyeche"
    msg = (f"This month: Tk {current_tk:.2f}\n"
           f"Limit: Tk {budget_tk:.2f}\n"
           f"Over by: Tk {over:.2f}")
    notify(title, msg)


if __name__ == "__main__":
    budget_breach(523.45, 500.0)
