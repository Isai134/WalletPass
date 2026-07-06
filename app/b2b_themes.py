from __future__ import annotations

"""Preview-only visual themes per vertical.

These tokens style the web preview around the pass. They never enter
pass.json: Wallet colors come from the catalog/tenant overrides, and iOS
controls the final rendering.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PreviewTheme:
    vertical: str
    accent: str        # CSS color for highlights/CTA ring
    page_glow: str     # rgba glow behind the card
    glyph: str         # small emblem shown next to the tenant name
    tagline: str       # short sellable line under the card


THEMES: dict[str, PreviewTheme] = {
    "romantic": PreviewTheme(
        vertical="romantic",
        accent="#ffb4a2",
        page_glow="rgba(255, 128, 128, 0.16)",
        glyph="♥",
        tagline="Una invitación hecha con código, guardada para siempre.",
    ),
    "pilates": PreviewTheme(
        vertical="pilates",
        accent="#b08968",
        page_glow="rgba(176, 137, 104, 0.18)",
        glyph="◦",
        tagline="Tu membresía del estudio, siempre contigo.",
    ),
    "gym": PreviewTheme(
        vertical="gym",
        accent="#ff5c35",
        page_glow="rgba(255, 92, 53, 0.20)",
        glyph="▲",
        tagline="Entrena. Escanea. Entra.",
    ),
    "wellness": PreviewTheme(
        vertical="wellness",
        accent="#c39a8b",
        page_glow="rgba(195, 154, 139, 0.18)",
        glyph="✿",
        tagline="Tu momento de bienestar, a un toque.",
    ),
    "events": PreviewTheme(
        vertical="events",
        accent="#d4af77",
        page_glow="rgba(212, 175, 119, 0.18)",
        glyph="★",
        tagline="Tu acceso, listo en Apple Wallet.",
    ),
    "loyalty": PreviewTheme(
        vertical="loyalty",
        accent="#8ecae6",
        page_glow="rgba(142, 202, 230, 0.16)",
        glyph="✦",
        tagline="Recompensas a un toque de distancia.",
    ),
}

_DEFAULT_THEME = PreviewTheme(
    vertical="default",
    accent="#9aa4b2",
    page_glow="rgba(154, 164, 178, 0.14)",
    glyph="●",
    tagline="Tu pase digital, siempre contigo.",
)


def get_theme(vertical: str) -> PreviewTheme:
    return THEMES.get(vertical, _DEFAULT_THEME)
