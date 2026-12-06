"""Draw the TextForge icon (dev only - needs Pillow)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SLATE = (30, 41, 59)
SLATE_DARK = (15, 23, 42)
AMBER = (245, 158, 11)
AMBER_DARK = (217, 119, 6)
PAPER = (248, 250, 252)
STEEL = (148, 163, 184)


def _hammer(s: int) -> Image.Image:
    """A hammer drawn on its own layer so it can be rotated."""
    size = int(s * 0.62)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    u = size / 100.0

    # head
    d.rounded_rectangle([int(4 * u), int(14 * u), int(96 * u), int(38 * u)],
                        radius=int(6 * u), fill=AMBER)
    # neck
    d.rectangle([int(42 * u), int(36 * u), int(58 * u), int(52 * u)], fill=AMBER_DARK)
    # handle
    d.rounded_rectangle([int(44 * u), int(50 * u), int(60 * u), int(96 * u)],
                        radius=int(7 * u), fill=AMBER_DARK)

    return layer.rotate(45, resample=Image.BICUBIC, expand=True)


def draw(size: int) -> Image.Image:
    scale = 8
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # rounded background
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=SLATE)
    d.rounded_rectangle([int(s * 0.035)] * 2 + [s - int(s * 0.035)] * 2,
                        radius=int(s * 0.19), outline=SLATE_DARK, width=int(s * 0.012))

    # the sheet of paper
    d.rounded_rectangle([int(s * 0.17), int(s * 0.14), int(s * 0.61), int(s * 0.74)],
                        radius=int(s * 0.04), fill=PAPER)

    # text lines on the sheet
    d.rectangle([int(s * 0.23), int(s * 0.25), int(s * 0.52), int(s * 0.30)], fill=STEEL)
    d.rectangle([int(s * 0.23), int(s * 0.35), int(s * 0.55), int(s * 0.40)], fill=STEEL)
    d.rectangle([int(s * 0.23), int(s * 0.45), int(s * 0.44), int(s * 0.50)], fill=STEEL)

    # the hammer, tilted and striking the sheet
    hammer = _hammer(s)
    img.alpha_composite(hammer, (int(s * 0.40), int(s * 0.34)))

    # sparks
    d.ellipse([int(s * 0.82), int(s * 0.26), int(s * 0.89), int(s * 0.33)], fill=AMBER)
    d.ellipse([int(s * 0.90), int(s * 0.37), int(s * 0.95), int(s * 0.42)], fill=AMBER_DARK)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    master = draw(1024)
    master.save(assets / "textforge.ico",
                sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    docs = root / "docs"
    docs.mkdir(exist_ok=True)
    master.resize((256, 256), Image.LANCZOS).save(docs / "icon.png")
    print("icon written")


if __name__ == "__main__":
    main()
