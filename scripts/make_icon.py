"""Generate the Diora application icon (PNG + ICO) with Pillow.

Design: a rounded square filled with the app's blue-violet gradient, a large
white ``D`` and a play triangle nested in its counter. The letter makes the
mark read as Diora even before the name is visible, while the triangle keeps
the "player" meaning. Simple shapes stay readable at 16 px in the taskbar.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 256
TOP = (99, 102, 241, 255)  # indigo-500 (#6366F1), the app accent
BOTTOM = (67, 56, 202, 255)  # indigo-700 (#4338CA)
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

# Geometry of the letter, in a 256 px box. The stem is a rounded rectangle and
# the bowl is the right half of an ellipse, which is the cleanest way to get a
# geometric "D" without depending on an installed font.
STEM = (62, 46, 116, 210)
BOWL = (32, 46, 196, 210)
COUNTER_STEM = (90, 74, 116, 182)
COUNTER_BOWL = (62, 74, 170, 182)
# Play triangle, optically centred inside the counter (a touch right).
PLAY = [(110, 102), (110, 154), (162, 128)]


def _gradient() -> Image.Image:
    column = Image.new("RGBA", (1, SIZE))
    for y in range(SIZE):
        ratio = y / (SIZE - 1)
        color = tuple(int(TOP[i] + (BOTTOM[i] - TOP[i]) * ratio) for i in range(4))
        column.putpixel((0, y), color)
    return column.resize((SIZE, SIZE), Image.Resampling.BILINEAR)


def _letter_mask() -> Image.Image:
    """White pixels where the D is, black where the counter should show."""
    mask = Image.new("L", (SIZE, SIZE), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(STEM, radius=12, fill=255)
    draw.pieslice(BOWL, start=270, end=90, fill=255)
    draw.rounded_rectangle(COUNTER_STEM, radius=8, fill=0)
    draw.pieslice(COUNTER_BOWL, start=270, end=90, fill=0)
    return mask


def build() -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((4, 4, SIZE - 4, SIZE - 4), radius=58, fill=255)
    canvas.paste(_gradient(), (0, 0), mask)

    draw = ImageDraw.Draw(canvas)
    # Soft inner highlight at the top, gives the flat icon a little depth.
    draw.rounded_rectangle((4, 4, SIZE - 4, SIZE - 4), radius=58, outline=(255, 255, 255, 38), width=3)

    white = Image.new("RGBA", (SIZE, SIZE), (255, 255, 255, 255))
    canvas.paste(white, (0, 0), _letter_mask())
    draw.polygon(PLAY, fill=(255, 255, 255, 255))
    return canvas


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    icon = build()
    png = assets / "icon.png"
    ico = assets / "icon.ico"
    icon.save(png)
    icon.save(ico, sizes=ICO_SIZES)
    icon.resize((64, 64), Image.Resampling.LANCZOS).save(assets / "icon-64.png")
    print(f"[icon] wrote {png} and {ico}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
