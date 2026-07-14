from __future__ import annotations

"""Platform-neutral branding contracts.

Nothing here knows about PassKit or Google Wallet. A theme is a brand
identity: colors, preview tokens, asset files and metadata. Wallet
platforms consume these specs through adapters (app.branding.adapters.*),
so adding another wallet later means adding an adapter, not changing
these types.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class BrandColors:
    """Core surface colors in "rgb(r, g, b)" form (validated at load)."""

    background: str
    foreground: str
    label: str


@dataclass(frozen=True)
class PreviewTokens:
    """Tokens for the web preview around the pass; they never enter a pass file."""

    accent: str      # #rrggbb highlight / CTA ring
    page_glow: str   # rgba(...) glow behind the preview card
    glyph: str       # 1-2 character emblem shown next to the tenant name
    tagline: str     # short sellable line under the card


@dataclass(frozen=True)
class AssetPalette:
    """Gradient palette used to *generate* placeholder art offline, never at runtime."""

    start: tuple[int, int, int]
    end: tuple[int, int, int]
    accent: tuple[int, int, int]


@dataclass(frozen=True)
class ThemeSpec:
    theme_id: str
    version: int
    display_name: str
    vertical: str | None
    colors: BrandColors
    # per-product color variants (keyed by product_id); products are a
    # DatePASS concept, not a wallet-platform concept
    color_variants: Mapping[str, BrandColors]
    preview: PreviewTokens
    asset_dir: Path
    asset_palette: AssetPalette | None = field(default=None)

    def colors_for(self, product_id: str | None = None) -> BrandColors:
        if product_id and product_id in self.color_variants:
            return self.color_variants[product_id]
        return self.colors


@dataclass(frozen=True)
class ResolvedBrandTheme:
    """Fully resolved branding for one tenant + product + pass.

    ``preset`` supplies the built-in fallback art and preview tokens. The
    remaining fields are the final values after applying tenant, product and
    one-off pass overrides. ``asset_refs`` contains private object-store keys;
    callers must never expose those keys directly to a browser.
    """

    preset: ThemeSpec
    colors: BrandColors
    logo_text: str
    asset_refs: Mapping[str, str]
    tenant_theme_version: int
    sources: Mapping[str, str]

    def snapshot(self) -> dict[str, object]:
        """Return the immutable, JSON-safe branding stored on an issued pass."""
        return {
            "schema_version": 1,
            "preset_id": self.preset.theme_id,
            "preset_version": self.preset.version,
            "tenant_theme_version": self.tenant_theme_version,
            "logo_text": self.logo_text,
            "colors": {
                "background": self.colors.background,
                "foreground": self.colors.foreground,
                "label": self.colors.label,
            },
            "assets": dict(self.asset_refs),
            "sources": dict(self.sources),
        }
