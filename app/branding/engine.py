from __future__ import annotations

"""Theme discovery, validation, caching and resolution.

A theme is a folder under app/branding/themes/ holding a theme.json plus
optional PNG assets. Adding a theme means adding a folder — no code edits.

Resolution is a cascade that never fails during pass emission:
explicit theme_id -> theme for the vertical -> base theme.
Asset lookup falls back per file:
theme folder -> legacy vertical assets -> base theme folder -> generic assets.
"""

import json
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

from .spec import AssetPalette, BrandColors, PreviewTokens, ThemeSpec
from .validation import ThemeValidationError, validate_theme_assets, validate_theme_document

THEME_ROOT = Path(__file__).parent / "themes"
GENERIC_ASSET_DIR = Path(__file__).parents[1] / "assets"
# The six built-in themes keep their placeholder art in the pre-engine
# location so existing bundles stay byte-identical; new themes ship art
# inside their own folder instead.
LEGACY_VERTICAL_ROOT = GENERIC_ASSET_DIR / "verticals"
BASE_THEME_ID = "base"


class UnknownThemeError(ValueError):
    pass


def _brand_colors(doc: dict) -> BrandColors:
    return BrandColors(background=doc["background"], foreground=doc["foreground"], label=doc["label"])


def _load_theme(theme_json: Path) -> ThemeSpec:
    folder = theme_json.parent
    try:
        doc = json.loads(theme_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ThemeValidationError(f"theme {folder.name!r}: theme.json is not valid JSON: {exc}") from exc
    validate_theme_document(doc, folder.name)
    validate_theme_assets(folder, folder.name)
    palette = doc.get("asset_palette")
    return ThemeSpec(
        theme_id=doc["theme_id"],
        version=doc["version"],
        display_name=doc["display_name"],
        vertical=doc.get("vertical"),
        colors=_brand_colors(doc["colors"]),
        color_variants=MappingProxyType(
            {product_id: _brand_colors(colors) for product_id, colors in doc.get("color_variants", {}).items()}
        ),
        preview=PreviewTokens(
            accent=doc["preview"]["accent"],
            page_glow=doc["preview"]["page_glow"],
            glyph=doc["preview"]["glyph"],
            tagline=doc["preview"]["tagline"],
        ),
        asset_dir=folder,
        asset_palette=AssetPalette(
            start=tuple(palette["start"]), end=tuple(palette["end"]), accent=tuple(palette["accent"])
        )
        if palette
        else None,
    )


@lru_cache(maxsize=1)
def _load_all() -> dict[str, ThemeSpec]:
    themes: dict[str, ThemeSpec] = {}
    for theme_json in sorted(THEME_ROOT.glob("*/theme.json")):
        spec = _load_theme(theme_json)
        themes[spec.theme_id] = spec
    if BASE_THEME_ID not in themes:
        raise ThemeValidationError(f"theme library must include the {BASE_THEME_ID!r} fallback theme")
    return themes


def clear_theme_cache() -> None:
    """Force a reload on next access (used by tests and tooling)."""
    _load_all.cache_clear()


def list_themes() -> tuple[ThemeSpec, ...]:
    return tuple(_load_all().values())


def get_theme(theme_id: str) -> ThemeSpec:
    """Strict lookup: unknown themes raise instead of silently falling back."""
    theme = _load_all().get((theme_id or "").strip())
    if theme is None:
        raise UnknownThemeError(f"Unknown theme_id: {theme_id!r}")
    return theme


def theme_for_vertical(vertical: str | None) -> ThemeSpec | None:
    if not vertical:
        return None
    themes = _load_all()
    # a theme named exactly like the vertical wins; otherwise first match
    exact = themes.get(vertical)
    if exact is not None and exact.vertical == vertical:
        return exact
    for theme in themes.values():
        if theme.vertical == vertical:
            return theme
    return None


def resolve_theme(theme_id: str | None = None, vertical: str | None = None) -> ThemeSpec:
    """Cascade resolution that never raises: theme_id -> vertical -> base."""
    themes = _load_all()
    if theme_id:
        theme = themes.get(theme_id.strip())
        if theme is not None:
            return theme
    by_vertical = theme_for_vertical(vertical)
    if by_vertical is not None:
        return by_vertical
    return themes[BASE_THEME_ID]


def resolve_asset(theme: ThemeSpec, filename: str) -> Path | None:
    """Per-file fallback: theme -> legacy vertical dir -> base theme -> generic."""
    candidates = [theme.asset_dir]
    if theme.vertical:
        candidates.append(LEGACY_VERTICAL_ROOT / theme.vertical)
    candidates.append(THEME_ROOT / BASE_THEME_ID)
    candidates.append(GENERIC_ASSET_DIR)
    for directory in candidates:
        path = directory / filename
        if path.exists():
            return path
    return None
