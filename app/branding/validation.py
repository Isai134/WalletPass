from __future__ import annotations

"""Validation for theme documents, colors and theme-folder assets.

Everything fails at *load time* (import / CI), never during pass emission:
a broken theme.json should stop a deploy, not a customer download.
"""

import re
from pathlib import Path
from typing import Any

_RGB_PATTERN = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$")
_HEX_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
_RGBA_PATTERN = re.compile(r"^rgba\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*(?:0|1|0?\.\d+)\s*\)$")

_THEME_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,39}$")

_REQUIRED_KEYS = {"theme_id", "version", "display_name", "colors", "preview"}
_ALLOWED_KEYS = _REQUIRED_KEYS | {"vertical", "color_variants", "asset_palette"}
_COLOR_KEYS = {"background", "foreground", "label"}
_PREVIEW_KEYS = {"accent", "page_glow", "glyph", "tagline"}
_PALETTE_KEYS = {"start", "end", "accent"}

# Expected pixel sizes for PNGs shipped inside a theme folder. The names and
# sizes follow Apple's PassKit asset table because Apple Wallet is the only
# platform integrated in this phase; a future adapter (e.g. Google Wallet)
# registers its own contract instead of changing this one.
ASSET_SIZES: dict[str, tuple[int, int]] = {
    "icon.png": (29, 29),
    "icon@2x.png": (58, 58),
    "icon@3x.png": (87, 87),
    "logo.png": (160, 50),
    "logo@2x.png": (320, 100),
    "logo@3x.png": (480, 150),
    "strip-store.png": (375, 144),
    "strip-store@2x.png": (750, 288),
    "strip-store@3x.png": (1125, 432),
    "strip-event.png": (375, 98),
    "strip-event@2x.png": (750, 196),
    "strip-event@3x.png": (1125, 294),
    "thumbnail.png": (90, 90),
    "thumbnail@2x.png": (180, 180),
    "thumbnail@3x.png": (270, 270),
    "background.png": (180, 220),
    "background@2x.png": (360, 440),
    "background@3x.png": (540, 660),
}


class ThemeValidationError(ValueError):
    """A theme document or its assets violate the branding contract."""


def is_wallet_rgb(value: object) -> bool:
    match = _RGB_PATTERN.match(str(value or "").strip())
    return bool(match) and all(0 <= int(channel) <= 255 for channel in match.groups())


def require_wallet_rgb(value: object, context: str) -> str:
    text = str(value or "").strip()
    if not is_wallet_rgb(text):
        raise ValueError(f"{context} must use the rgb(r, g, b) format with channels 0-255")
    return text


def rgb_channels(value: object, context: str = "color") -> tuple[int, int, int]:
    """Parse a canonical Wallet RGB color."""
    text = require_wallet_rgb(value, context)
    match = _RGB_PATTERN.match(text)
    assert match is not None  # guarded by require_wallet_rgb
    return tuple(int(channel) for channel in match.groups())  # type: ignore[return-value]


def normalize_wallet_color(value: object, context: str = "color") -> str:
    """Accept dashboard-friendly hex or Wallet RGB and store canonical RGB."""
    text = str(value or "").strip()
    if _HEX_PATTERN.fullmatch(text):
        channels = tuple(int(text[index : index + 2], 16) for index in (1, 3, 5))
        return f"rgb({channels[0]}, {channels[1]}, {channels[2]})"
    channels = rgb_channels(text, context)
    return f"rgb({channels[0]}, {channels[1]}, {channels[2]})"


def wallet_color_to_hex(value: object) -> str:
    channels = rgb_channels(value)
    return "#" + "".join(f"{channel:02x}" for channel in channels)


def _relative_luminance(value: object) -> float:
    def channel_luminance(channel: int) -> float:
        normalized = channel / 255
        return normalized / 12.92 if normalized <= 0.04045 else ((normalized + 0.055) / 1.055) ** 2.4

    red, green, blue = rgb_channels(value)
    return 0.2126 * channel_luminance(red) + 0.7152 * channel_luminance(green) + 0.0722 * channel_luminance(blue)


def color_contrast(first: object, second: object) -> float:
    lighter, darker = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def validate_readable_colors(background: str, foreground: str, label: str) -> None:
    """Reject combinations that would make Wallet fields unreadable.

    Wallet text is often large, so 3:1 is a practical floor for values. Labels
    are smaller but visually secondary; 2:1 prevents them disappearing while
    preserving the softer palettes used by the built-in presets.
    """
    foreground_ratio = color_contrast(background, foreground)
    label_ratio = color_contrast(background, label)
    if foreground_ratio < 3:
        raise ValueError(f"foreground/background contrast must be at least 3:1 (received {foreground_ratio:.2f}:1)")
    if label_ratio < 2:
        raise ValueError(f"label/background contrast must be at least 2:1 (received {label_ratio:.2f}:1)")


def accessible_text_colors(background: str) -> tuple[str, str]:
    """Choose safe text colors when migrating a legacy brand_color."""
    canonical = normalize_wallet_color(background)
    dark = "rgb(24, 27, 35)"
    light = "rgb(255, 255, 255)"
    foreground = light if color_contrast(canonical, light) >= color_contrast(canonical, dark) else dark
    return foreground, foreground


def _require_colors(doc: dict[str, Any], key: str, context: str) -> None:
    colors = doc.get(key)
    if not isinstance(colors, dict) or set(colors) != _COLOR_KEYS:
        raise ThemeValidationError(f"{context}: {key!r} must define exactly {sorted(_COLOR_KEYS)}")
    for name, value in colors.items():
        try:
            require_wallet_rgb(value, f"{context}: {key}.{name}")
        except ValueError as exc:
            raise ThemeValidationError(str(exc)) from exc


def _channel_triplet(value: Any, context: str) -> tuple[int, int, int]:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(isinstance(channel, int) and 0 <= channel <= 255 for channel in value)
    ):
        raise ThemeValidationError(f"{context} must be a list of three 0-255 integers")
    return tuple(value)  # type: ignore[return-value]


def validate_theme_document(doc: Any, folder_name: str) -> None:
    """Strict schema check for a parsed theme.json; raises ThemeValidationError."""
    context = f"theme {folder_name!r}"
    if not isinstance(doc, dict):
        raise ThemeValidationError(f"{context}: theme.json must contain a JSON object")
    unknown = set(doc) - _ALLOWED_KEYS
    if unknown:
        raise ThemeValidationError(f"{context}: unknown keys {sorted(unknown)}")
    missing = _REQUIRED_KEYS - set(doc)
    if missing:
        raise ThemeValidationError(f"{context}: missing keys {sorted(missing)}")

    theme_id = doc["theme_id"]
    if not isinstance(theme_id, str) or not _THEME_ID_PATTERN.match(theme_id):
        raise ThemeValidationError(f"{context}: theme_id must match {_THEME_ID_PATTERN.pattern}")
    if theme_id != folder_name:
        raise ThemeValidationError(f"{context}: theme_id {theme_id!r} must match its folder name")
    if not isinstance(doc["version"], int) or isinstance(doc["version"], bool) or doc["version"] < 1:
        raise ThemeValidationError(f"{context}: version must be a positive integer")
    if not isinstance(doc["display_name"], str) or not doc["display_name"].strip():
        raise ThemeValidationError(f"{context}: display_name must be a non-empty string")
    vertical = doc.get("vertical")
    if vertical is not None and (not isinstance(vertical, str) or not vertical.strip()):
        raise ThemeValidationError(f"{context}: vertical must be null or a non-empty string")

    _require_colors(doc, "colors", context)

    variants = doc.get("color_variants", {})
    if not isinstance(variants, dict):
        raise ThemeValidationError(f"{context}: color_variants must be an object keyed by product_id")
    for product_id in variants:
        if not isinstance(product_id, str) or not product_id.strip():
            raise ThemeValidationError(f"{context}: color_variants keys must be product ids")
        _require_colors(variants, product_id, context)

    preview = doc.get("preview")
    if not isinstance(preview, dict) or set(preview) != _PREVIEW_KEYS:
        raise ThemeValidationError(f"{context}: preview must define exactly {sorted(_PREVIEW_KEYS)}")
    # accent and page_glow are injected into preview CSS, so they are format-locked
    if not isinstance(preview["accent"], str) or not _HEX_PATTERN.match(preview["accent"]):
        raise ThemeValidationError(f"{context}: preview.accent must be a #rrggbb color")
    if not isinstance(preview["page_glow"], str) or not _RGBA_PATTERN.match(preview["page_glow"].strip()):
        raise ThemeValidationError(f"{context}: preview.page_glow must be an rgba(r, g, b, a) color")
    if not isinstance(preview["glyph"], str) or not 1 <= len(preview["glyph"]) <= 2:
        raise ThemeValidationError(f"{context}: preview.glyph must be 1-2 characters")
    if not isinstance(preview["tagline"], str) or not preview["tagline"].strip() or len(preview["tagline"]) > 90:
        raise ThemeValidationError(f"{context}: preview.tagline must be a string of at most 90 characters")

    palette = doc.get("asset_palette")
    if palette is not None:
        if not isinstance(palette, dict) or set(palette) != _PALETTE_KEYS:
            raise ThemeValidationError(f"{context}: asset_palette must define exactly {sorted(_PALETTE_KEYS)}")
        for key in _PALETTE_KEYS:
            _channel_triplet(palette[key], f"{context}: asset_palette.{key}")


def validate_theme_assets(directory: Path, folder_name: str) -> None:
    """Check every PNG inside a theme folder against the asset size table."""
    context = f"theme {folder_name!r}"
    for png in sorted(directory.glob("*.png")):
        expected = ASSET_SIZES.get(png.name)
        if expected is None:
            raise ThemeValidationError(
                f"{context}: unexpected asset {png.name!r}; allowed names: {sorted(ASSET_SIZES)}"
            )
        from PIL import Image  # local import: Pillow only loads when themes ship art

        with Image.open(png) as image:
            if image.size != expected:
                raise ThemeValidationError(
                    f"{context}: {png.name} is {image.size[0]}x{image.size[1]}, expected {expected[0]}x{expected[1]}"
                )
