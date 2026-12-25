"""System tray icon. Optional — only loads if pystray + PIL are happy."""
from __future__ import annotations

import sys
import threading
from typing import Callable

try:
    if sys.platform == "darwin":
        raise ImportError("no tray on macOS: it needs the main thread Tk owns")
    import pystray  # type: ignore
    from PIL import Image, ImageDraw  # type: ignore
    _OK = True
except Exception:
    _OK = False

try:
    from branding import tray_png, APP_NAME
except Exception:
    tray_png = lambda: None  # noqa: E731
    APP_NAME = "Biddut Meter"


def _load_icon_image() -> "Image.Image":
    """Load tray.png from assets, or fall back to a generated icon."""
    p = tray_png()
    if p is not None:
        try:
            if p.exists():
                return Image.open(p)
        except Exception:
            pass
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, size - 2, size - 2), fill=(20, 100, 180, 255))
    bolt = [(34, 8), (18, 36), (28, 36), (22, 56), (44, 28), (32, 28), (38, 8)]
    d.polygon(bolt, fill=(255, 220, 60, 255))
    return img


class TrayIcon:
    def __init__(self,
                 on_show: Callable[[], None],
                 on_quit: Callable[[], None],
                 title: str = APP_NAME):
        if not _OK:
            self.icon = None
            return
        image = _load_icon_image()
        menu = pystray.Menu(
            pystray.MenuItem("Show Dashboard", lambda *_: on_show(), default=True),
            pystray.MenuItem("Quit", lambda *_: on_quit()),
        )
        self.icon = pystray.Icon("biddut", image, title, menu)

    def run_in_background(self) -> None:
        if not self.icon:
            return
        t = threading.Thread(target=self.icon.run, daemon=True)
        t.start()

    def update_title(self, text: str) -> None:
        if self.icon:
            try:
                self.icon.title = text
            except Exception:
                pass

    def stop(self) -> None:
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass
