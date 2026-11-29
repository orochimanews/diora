"""Generate the Diora application icon (PNG + ICO) with Pillow.

Design: a rounded square in the app's violet gradient, with a white play
triangle. Simple enough to stay readable at 16 px in the taskbar.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 256
TOP = (139, 92, 246, 255)  # accent violet
BOTTOM = (67, 56, 202, 255)  # indigo
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def _gradient() -> Image.Image:
    column = Image.new("RGBA", (1, SIZE))
    for y in range(SIZE):
        ratio = y / (SIZE - 1)
        color = tuple(int(TOP[i] + (BOTTOM[i] - TOP[i]) * ratio) for i in range(4))
        column.putpixel((0, y), color)
    return column.resize((SIZE, SIZE), Image.Resampling.BILINEAR)


def build() -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((4, 4, SIZE - 4, SIZE - 4), radius=58, fill=255)
    canvas.paste(_gradient(), (0, 0), mask)

    draw = ImageDraw.Draw(canvas)
    # Soft inner highlight at the top, gives the flat icon a little depth.
    draw.rounded_rectangle((4, 4, SIZE - 4, SIZE - 4), radius=58, outline=(255, 255, 255, 38), width=3)

    # Play triangle, optically centred (slightly right of the geometric centre).
    draw.polygon([(102, 74), (102, 182), (188, 128)], fill=(255, 255, 255, 255))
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
