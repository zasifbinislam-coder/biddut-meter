"""Brand assets + helpers for applying the icon to Tk windows."""
from __future__ import annotations

import sys
from pathlib import Path

APP_NAME = "Biddut Meter"
APP_TAGLINE = "PC Electricity Tracker"
APP_VERSION = "1.0.0"
APP_PUBLISHER = "Zasif Bin Islam"


def asset_dir() -> Path:
    """Resolve the asset directory whether running as script or frozen exe."""
    if getattr(sys, "frozen", False):
        # PyInstaller bundle — assets sit alongside the exe in _MEIPASS or next to it
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).parent
    return base / "assets"


def icon_ico() -> Path:
    return asset_dir() / "icon.ico"


def icon_png() -> Path:
    return asset_dir() / "icon.png"


def tray_png() -> Path:
    return asset_dir() / "tray.png"


def apply_window_icon(window) -> None:
    """Set the window's title-bar / taskbar icon on Windows."""
    ico = icon_ico()
    if ico.exists():
        try:
            window.iconbitmap(default=str(ico))
            return
        except Exception:
            pass
    png = icon_png()
    if png.exists():
        try:
            from PIL import Image, ImageTk
            img = Image.open(png)
            window._app_icon = ImageTk.PhotoImage(img)  # keep ref
            window.iconphoto(True, window._app_icon)
        except Exception:
            pass
