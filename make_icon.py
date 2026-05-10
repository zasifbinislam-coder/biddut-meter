"""Generate the app icon (icon.ico + icon.png).

Run once to produce a multi-resolution Windows .ico bundling all the standard
icon sizes (16, 24, 32, 48, 64, 128, 256). The design is a stylised analog
energy meter dial with a lightning bolt across it — fits "Biddut Meter".
"""
from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


OUT = Path(__file__).parent / "assets"
OUT.mkdir(exist_ok=True)


def make(size: int) -> Image.Image:
    s = size
    scale = s / 256.0
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # --- Background plate: rounded blue-cyan gradient circle ----------------
    pad = int(6 * scale)
    # Outer ring
    d.ellipse((pad, pad, s - pad, s - pad), fill=(15, 38, 67, 255))
    # Inner face (slightly inset)
    inset = int(18 * scale)
    d.ellipse((inset, inset, s - inset, s - inset), fill=(20, 60, 110, 255))
    # Subtle inner highlight
    hi_inset = int(30 * scale)
    for i in range(int(8 * scale)):
        a = int(60 - i * 6)
        if a <= 0:
            break
        d.ellipse(
            (hi_inset + i, hi_inset + i,
             s - hi_inset - i, s - hi_inset - i * 2),
            outline=(80, 160, 255, a), width=1)

    # --- Tick marks around the dial (meter feel) ---------------------------
    cx, cy = s / 2, s / 2
    r_out = (s / 2) - int(22 * scale)
    r_in = r_out - int(10 * scale)
    for ang_deg in range(-120, 121, 20):
        a = math.radians(ang_deg - 90)
        x1, y1 = cx + r_out * math.cos(a), cy + r_out * math.sin(a)
        x2, y2 = cx + r_in * math.cos(a), cy + r_in * math.sin(a)
        d.line((x1, y1, x2, y2), fill=(160, 200, 240, 200),
               width=max(1, int(2 * scale)))

    # --- Lightning bolt (centre piece) -------------------------------------
    # Geometry tuned at 256 then scaled
    bolt = [
        (152, 36),   # top right
        (90, 132),
        (124, 132),
        (104, 224),  # bottom point
        (172, 116),
        (134, 116),
        (170, 36),
    ]
    bolt_s = [(x * scale, y * scale) for (x, y) in bolt]

    # Soft glow behind the bolt (blurred copy)
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.polygon(bolt_s, fill=(255, 220, 80, 230))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(1, int(4 * scale))))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    # Main bolt
    d.polygon(bolt_s, fill=(255, 220, 60, 255))
    # Bolt highlight
    hi = [(p[0], p[1] - max(1, int(2 * scale))) for p in bolt_s[:3]]
    d.polygon([bolt_s[0], (bolt_s[0][0] - 6 * scale, bolt_s[0][1] + 8 * scale),
               bolt_s[1]], fill=(255, 240, 140, 200))

    return img


def main() -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [make(s) for s in sizes]
    ico_path = OUT / "icon.ico"
    # PIL .ico writer wants the largest image first with size mapping
    images[-1].save(ico_path, format="ICO",
                    sizes=[(s, s) for s in sizes])
    # Also save the 256 PNG for use as Tk window icon
    png_path = OUT / "icon.png"
    images[-1].save(png_path, format="PNG")
    # Small PNG for tray
    tray_path = OUT / "tray.png"
    make(64).save(tray_path, format="PNG")
    print(f"Wrote {ico_path}")
    print(f"Wrote {png_path}")
    print(f"Wrote {tray_path}")


if __name__ == "__main__":
    main()
