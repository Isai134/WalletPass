"""Platform-neutral branding: theme specs, engine and wallet adapters.

Import the engine API from here; wallet-specific mapping lives in
app.branding.adapters.* and is imported explicitly by its consumers so the
core never depends on any wallet platform.
"""

from .engine import (
    BASE_THEME_ID,
    UnknownThemeError,
    clear_theme_cache,
    get_theme,
    list_themes,
    resolve_asset,
    resolve_theme,
    theme_for_vertical,
)
from .spec import AssetPalette, BrandColors, PreviewTokens, ThemeSpec
from .validation import ThemeValidationError, is_wallet_rgb, require_wallet_rgb

__all__ = [
    "BASE_THEME_ID",
    "AssetPalette",
    "BrandColors",
    "PreviewTokens",
    "ThemeSpec",
    "ThemeValidationError",
    "UnknownThemeError",
    "clear_theme_cache",
    "get_theme",
    "is_wallet_rgb",
    "list_themes",
    "require_wallet_rgb",
    "resolve_asset",
    "resolve_theme",
    "theme_for_vertical",
]
