"""Generate premium placeholder Wallet assets per vertical.

Run from the repo root:

    python scripts/generate_vertical_assets.py

Writes small PNGs into app/assets/verticals/{vertical}/. These are brand-neutral
gradients meant to be replaced by each tenant's real art. Sizes follow Apple's
PassKit asset table (@1x/@2x):

    icon         29x29 / 58x58     (required in every pass; also shown in Mail)
    logo         160x50 / 320x100  (top-left of the pass; Wallet scales down)
    strip-store  375x144 / 750x288 (storeCard and coupon strip)
    strip-event  375x98 / 750x196  (eventTicket strip; excludes background.png)

Real deployments should also consider thumbnail (90x90) for generic passes and
background (180x220) for eventTicket; Wallet ignores assets a style does not
support, so we only ship what the catalog styles use.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT_DIR = Path(__file__).resolve().parent.parent / "app" / "assets" / "verticals"

# start, end, accent (RGB) per vertical — mirrors app/b2b_catalog.py palettes
PALETTES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = {
    "pilates": ((242, 236, 228), (216, 203, 187), (150, 114, 82)),
    "gym": ((13, 17, 23), (32, 40, 51), (255, 92, 53)),
    "wellness": ((250, 246, 243), (232, 219, 212), (176, 126, 110)),
    "events": ((10, 14, 26), (26, 34, 58), (212, 175, 119)),
    "loyalty": ((22, 33, 46), (38, 54, 73), (214, 178, 106)),
    "romantic": ((24, 27, 35), (48, 38, 56), (255, 180, 162)),
}


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def diagonal_gradient(size: tuple[int, int], start, end) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    pixels = image.load()
    span = (width - 1) + (height - 1) or 1
    for y in range(height):
        for x in range(width):
            pixels[x, y] = _lerp(start, end, (x + y) / span)
    return image


def make_icon(size: int, start, end, accent) -> Image.Image:
    image = diagonal_gradient((size, size), start, end)
    draw = ImageDraw.Draw(image)
    radius = max(2, size // 7)
    center = (round(size * 0.68), round(size * 0.32))
    draw.ellipse(
        [center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius],
        fill=accent,
    )
    return image


def make_logo(width: int, height: int, accent) -> Image.Image:
    """Transparent logo: accent lozenge + dot, readable on any card color."""
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    pad = height // 5
    bar_height = height - 2 * pad
    draw.rounded_rectangle(
        [pad, pad, pad + bar_height * 3, pad + bar_height],
        radius=bar_height // 2,
        fill=accent + (230,),
    )
    dot_r = bar_height // 3
    cx = pad + bar_height * 3 + dot_r * 2
    cy = height // 2
    draw.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r], fill=accent + (160,))
    return image


def make_strip(width: int, height: int, start, end, accent) -> Image.Image:
    image = diagonal_gradient((width, height), start, end)
    draw = ImageDraw.Draw(image, "RGBA")
    # soft accent sweep near the right edge
    for index in range(3):
        offset = round(width * (0.62 + index * 0.13))
        draw.polygon(
            [(offset, 0), (offset + width // 9, 0), (offset - width // 6, height), (offset - width // 6 - width // 9, height)],
            fill=accent + (18 + index * 8,),
        )
    return image


def main() -> None:
    for vertical, (start, end, accent) in PALETTES.items():
        target = OUT_DIR / vertical
        target.mkdir(parents=True, exist_ok=True)
        for stale in ("strip.png", "strip@2x.png"):
            (target / stale).unlink(missing_ok=True)
        make_icon(29, start, end, accent).save(target / "icon.png", optimize=True)
        make_icon(58, start, end, accent).save(target / "icon@2x.png", optimize=True)
        make_logo(160, 50, accent).save(target / "logo.png", optimize=True)
        make_logo(320, 100, accent).save(target / "logo@2x.png", optimize=True)
        make_strip(375, 144, start, end, accent).save(target / "strip-store.png", optimize=True)
        make_strip(750, 288, start, end, accent).save(target / "strip-store@2x.png", optimize=True)
        make_strip(375, 98, start, end, accent).save(target / "strip-event.png", optimize=True)
        make_strip(750, 196, start, end, accent).save(target / "strip-event@2x.png", optimize=True)
        print(f"{vertical}: 8 assets -> {target}")


if __name__ == "__main__":
    main()
