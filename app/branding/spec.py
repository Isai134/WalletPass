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
