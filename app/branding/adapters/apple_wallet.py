from __future__ import annotations

"""Apple Wallet adapter: maps neutral branding onto PassKit concepts.

This is the only branding module allowed to know PassKit rules (which
styles render a strip, which files a bundle requires). It returns plain
file bytes; manifest hashing and PKCS#7 signing stay in app.wallet_pass.
"""

from ..engine import resolve_asset
from ..spec import BrandColors, ThemeSpec

# every .pkpass must ship an icon; DatePASS also always ships a logo
REQUIRED_BUNDLE_ASSETS = ("icon.png", "icon@2x.png", "logo.png", "logo@2x.png")

# strip images only render on these styles; boardingPass/generic ignore them.
# Sizes differ per style (storeCard/coupon 375x144, eventTicket 375x98), so
# themes ship one source pair per size and we embed it as strip.png.
# Note: an eventTicket with a strip must not also ship background.png.
_STRIP_SOURCES = {
    "storeCard": ("strip-store.png", "strip-store@2x.png", "strip-store@3x.png"),
    "coupon": ("strip-store.png", "strip-store@2x.png", "strip-store@3x.png"),
    "eventTicket": ("strip-event.png", "strip-event@2x.png", "strip-event@3x.png"),
}


def wallet_colors(theme: ThemeSpec, product_id: str | None = None) -> dict[str, str]:
    """Map brand colors for a product onto pass.json color keys."""
    colors: BrandColors = theme.colors_for(product_id)
    return {
        "backgroundColor": colors.background,
        "foregroundColor": colors.foreground,
        "labelColor": colors.label,
    }


def bundle_asset_files(
    theme: ThemeSpec,
    pass_style: str | None = None,
    include_strip: bool = True,
    include_thumbnail: bool = True,
    custom_assets: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    """Resolve the image files for a .pkpass bundle under a theme.

    Icon and logo pairs always resolve (the engine falls back to the generic
    assets); strips are optional and only embedded for styles that render
    them. Callers pass include_strip=False when a user photo already
    provides the strip.
    """
    custom_assets = custom_assets or {}
    files: dict[str, bytes] = {}

    def asset_bytes(filename: str) -> bytes | None:
        if filename in custom_assets:
            return custom_assets[filename]
        path = resolve_asset(theme, filename)
        return path.read_bytes() if path is not None else None

    for filename in REQUIRED_BUNDLE_ASSETS:
        payload = asset_bytes(filename)
        if payload is None:
            raise RuntimeError(f"Required pass asset is missing: {filename} (theme {theme.theme_id!r})")
        files[filename] = payload
    for filename in ("icon@3x.png", "logo@3x.png"):
        payload = asset_bytes(filename)
        if payload is not None:
            files[filename] = payload
    if include_strip and pass_style:
        sources = _STRIP_SOURCES.get(pass_style)
        if sources:
            for source, target in zip(sources, ("strip.png", "strip@2x.png", "strip@3x.png")):
                payload = asset_bytes(source)
                if payload is not None:
                    files[target] = payload
    # Apple forbids thumbnail/background when an event ticket has a strip.
    supports_thumbnail = pass_style == "generic" or (pass_style == "eventTicket" and "strip.png" not in files)
    if include_thumbnail and supports_thumbnail:
        for filename in ("thumbnail.png", "thumbnail@2x.png", "thumbnail@3x.png"):
            payload = asset_bytes(filename)
            if payload is not None:
                files[filename] = payload
    return files
