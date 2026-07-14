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
from .spec import AssetPalette, BrandColors, PreviewTokens, ResolvedBrandTheme, ThemeSpec
from .tenant_theme import (
    BRAND_THEME_KIND,
    BRAND_THEME_SCHEMA_VERSION,
    brand_theme_item_id,
    configured_asset_kinds,
    get_or_create_brand_theme,
    new_brand_theme_item,
    public_brand_theme,
    resolve_tenant_brand_theme,
)
from .validation import (
    ThemeValidationError,
    color_contrast,
    is_wallet_rgb,
    normalize_wallet_color,
    require_wallet_rgb,
    validate_readable_colors,
    wallet_color_to_hex,
)

__all__ = [
    "BASE_THEME_ID",
    "BRAND_THEME_KIND",
    "BRAND_THEME_SCHEMA_VERSION",
    "AssetPalette",
    "BrandColors",
    "PreviewTokens",
    "ResolvedBrandTheme",
    "ThemeSpec",
    "ThemeValidationError",
    "UnknownThemeError",
    "brand_theme_item_id",
    "clear_theme_cache",
    "color_contrast",
    "configured_asset_kinds",
    "get_theme",
    "get_or_create_brand_theme",
    "is_wallet_rgb",
    "list_themes",
    "new_brand_theme_item",
    "normalize_wallet_color",
    "public_brand_theme",
    "require_wallet_rgb",
    "resolve_asset",
    "resolve_theme",
    "resolve_tenant_brand_theme",
    "theme_for_vertical",
    "validate_readable_colors",
    "wallet_color_to_hex",
]
