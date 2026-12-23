"""1200x630 title card for each guide, shown when the link is shared."""
from __future__ import annotations

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
         "C:/Windows/Fonts/arialbd.ttf"]
BLUE, WHITE, RED = (23, 50, 92), (250, 252, 253), (214, 69, 48)


def _font(size: int):
    for p in FONTS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def make_card(title: str, site_name: str, out: Path) -> None:
    img = Image.new("RGB", (1200, 630), BLUE)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([28, 28, 1172, 602], radius=44, fill=WHITE)
    d.ellipse([84, 88, 112, 116], fill=RED)
    d.text((130, 82), site_name, font=_font(32), fill=BLUE)
    size = 72 if len(title) < 45 else 60
    y = 190
    for line in textwrap.wrap(title, width=24 if size == 72 else 29)[:4]:
        d.text((84, y), line, font=_font(size), fill=BLUE)
        y += int(size * 1.24)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
