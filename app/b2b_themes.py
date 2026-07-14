from __future__ import annotations

"""Preview-only visual themes per vertical (compatibility facade).

Token values now live in the branding theme library
(app/branding/themes/{theme_id}/theme.json); this module keeps the
PreviewTheme shape the preview pages consume. These tokens style the web
preview around the pass and never enter pass.json: Wallet colors come from
the catalog/tenant overrides, and iOS controls the final rendering.
"""

from dataclasses import dataclass

from .branding import resolve_theme


@dataclass(frozen=True)
class PreviewTheme:
    vertical: str
    accent: str        # CSS color for highlights/CTA ring
    page_glow: str     # rgba glow behind the card
    glyph: str         # small emblem shown next to the tenant name
    tagline: str       # short sellable line under the card


def get_theme(vertical: str) -> PreviewTheme:
    spec = resolve_theme(vertical=vertical)
    return PreviewTheme(
        vertical=spec.vertical or "default",
        accent=spec.preview.accent,
        page_glow=spec.preview.page_glow,
        glyph=spec.preview.glyph,
        tagline=spec.preview.tagline,
    )
