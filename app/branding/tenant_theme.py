from __future__ import annotations

"""Tenant-owned brand themes and deterministic resolution.

Static presets remain filesystem-backed. A tenant record stores only its
choices and private asset references, keeping the persistence model small and
allowing presets to evolve independently. Issued passes persist a fully
resolved snapshot so later tenant edits do not unexpectedly rebrand them.
"""

from types import MappingProxyType
from typing import Any

from .engine import get_theme, resolve_theme
from .spec import BrandColors, ResolvedBrandTheme
from .validation import accessible_text_colors, normalize_wallet_color, validate_readable_colors

BRAND_THEME_KIND = "brand_theme"
BRAND_THEME_SCHEMA_VERSION = 1


def brand_theme_item_id(tenant_id: str) -> str:
    return f"brand-theme#{tenant_id}"


def _valid_legacy_background(value: object) -> str | None:
    if not str(value or "").strip():
        return None
    try:
        return normalize_wallet_color(value, "brand_color")
    except ValueError:
        return None


def new_brand_theme_item(tenant: dict[str, Any], now: str) -> dict[str, Any]:
    """Build the v1 record, lazily migrating safe legacy tenant fields."""
    preset = resolve_theme(vertical=str(tenant.get("vertical") or ""))
    colors: dict[str, str] = {}
    migrated_background = _valid_legacy_background(tenant.get("brand_color"))
    if migrated_background:
        foreground, label = accessible_text_colors(migrated_background)
        colors = {"background": migrated_background, "foreground": foreground, "label": label}
    legacy_logo_url = str(tenant.get("logo_url") or "").strip()
    return {
        "id": brand_theme_item_id(tenant["id"]),
        "kind": BRAND_THEME_KIND,
        "tenant_id": tenant["id"],
        "schema_version": BRAND_THEME_SCHEMA_VERSION,
        "version": 1,
        "preset_id": preset.theme_id,
        "logo_text": None,
        "colors": colors,
        "assets": {},
        "asset_metadata": {},
        "product_overrides": {},
        # External legacy logo URLs are intentionally not fetched (SSRF and
        # nondeterministic-build risk). The dashboard asks for a direct upload.
        "legacy_logo_url": legacy_logo_url,
        "migration_source": "legacy_tenant_fields" if migrated_background or legacy_logo_url else "default",
        "created_at": now,
        "updated_at": now,
    }


def get_or_create_brand_theme(repo: Any, tenant: dict[str, Any], now: str) -> dict[str, Any]:
    """Load a tenant theme or create its deterministic lazy-migration record."""
    item_id = brand_theme_item_id(tenant["id"])
    existing = repo.get(item_id)
    if existing:
        if existing.get("kind") != BRAND_THEME_KIND or existing.get("tenant_id") != tenant["id"]:
            raise ValueError("Invalid brand theme record")
        return existing
    candidate = new_brand_theme_item(tenant, now)
    try:
        repo.create(candidate)
        return candidate
    except Exception:
        # A concurrent first read may have won the conditional create.
        existing = repo.get(item_id)
        if existing and existing.get("kind") == BRAND_THEME_KIND and existing.get("tenant_id") == tenant["id"]:
            return existing
        raise


def _clean_color_layer(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    output: dict[str, str] = {}
    for key in ("background", "foreground", "label"):
        candidate = value.get(key)
        if candidate not in (None, ""):
            try:
                output[key] = normalize_wallet_color(candidate, f"colors.{key}")
            except ValueError:
                # Stored legacy/corrupt values are ignored so preset fallbacks
                # keep pass emission available. API writes validate strictly.
                continue
    return output


def _clean_asset_refs(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(filename): str(key)
        for filename, key in value.items()
        if isinstance(filename, str) and isinstance(key, str) and key.startswith("brand-assets/")
    }


def resolve_tenant_brand_theme(
    tenant: dict[str, Any],
    product: Any,
    theme_item: dict[str, Any] | None,
    pass_override: dict[str, Any] | None = None,
    *,
    strict_config: bool = False,
) -> ResolvedBrandTheme:
    """Resolve pass > product > tenant > preset > global fallbacks."""
    theme_item = theme_item or {}
    product_overrides = theme_item.get("product_overrides") or {}
    product_override = product_overrides.get(product.product_id, {}) if isinstance(product_overrides, dict) else {}
    if not isinstance(product_override, dict):
        product_override = {}
    pass_override = pass_override or {}

    preset_candidates = (
        pass_override.get("preset_id"),
        product_override.get("preset_id"),
        theme_item.get("preset_id"),
    )
    preset = None
    preset_source = "vertical"
    for source, candidate in zip(("pass", "product", "tenant"), preset_candidates):
        if not candidate:
            continue
        try:
            preset = get_theme(str(candidate))
            preset_source = source
            break
        except ValueError:
            continue
    if preset is None:
        preset = resolve_theme(vertical=product.vertical)

    base = preset.colors_for(product.product_id)
    colors = {"background": base.background, "foreground": base.foreground, "label": base.label}
    color_source = "preset"
    for source, layer in (
        ("tenant", theme_item.get("colors")),
        ("product", product_override.get("colors")),
        ("pass", pass_override.get("colors")),
    ):
        cleaned = _clean_color_layer(layer)
        if cleaned:
            candidate = {**colors, **cleaned}
            try:
                validate_readable_colors(candidate["background"], candidate["foreground"], candidate["label"])
            except ValueError:
                if strict_config or source == "pass":
                    raise
                continue
            colors = candidate
            color_source = source
    validate_readable_colors(colors["background"], colors["foreground"], colors["label"])

    logo_text = str(tenant.get("name") or product.display_name)
    logo_source = "tenant_name"
    for source, layer in (("tenant", theme_item), ("product", product_override), ("pass", pass_override)):
        if isinstance(layer, dict) and "logo_text" in layer and layer.get("logo_text") is not None:
            candidate = str(layer.get("logo_text") or "").strip()
            if len(candidate) > 40:
                if strict_config or source == "pass":
                    raise ValueError("logo_text must be at most 40 characters")
                continue
            logo_text = candidate
            logo_source = source

    assets = _clean_asset_refs(theme_item.get("assets"))
    asset_source = "tenant" if assets else "preset"
    product_assets = _clean_asset_refs(product_override.get("assets"))
    if product_assets:
        assets.update(product_assets)
        asset_source = "product"

    return ResolvedBrandTheme(
        preset=preset,
        colors=BrandColors(**colors),
        logo_text=logo_text,
        asset_refs=MappingProxyType(assets),
        tenant_theme_version=int(theme_item.get("version") or 0),
        sources=MappingProxyType(
            {"preset": preset_source, "colors": color_source, "logo_text": logo_source, "assets": asset_source}
        ),
    )


def configured_asset_kinds(asset_refs: object) -> dict[str, bool]:
    refs = _clean_asset_refs(asset_refs)
    return {
        "icon": any(name.startswith("icon") for name in refs),
        "logo": any(name.startswith("logo") for name in refs),
        "strip": any(name.startswith("strip-") for name in refs),
        "thumbnail": any(name.startswith("thumbnail") for name in refs),
    }


def public_brand_theme(theme_item: dict[str, Any]) -> dict[str, Any]:
    """Serialize configuration without leaking private object-store keys."""
    overrides: dict[str, Any] = {}
    for product_id, raw in (theme_item.get("product_overrides") or {}).items():
        if not isinstance(raw, dict):
            continue
        overrides[product_id] = {
            "preset_id": raw.get("preset_id"),
            "logo_text": raw.get("logo_text"),
            "colors": _clean_color_layer(raw.get("colors")),
            "assets": configured_asset_kinds(raw.get("assets")),
        }
    return {
        "schema_version": int(theme_item.get("schema_version") or BRAND_THEME_SCHEMA_VERSION),
        "version": int(theme_item.get("version") or 1),
        "preset_id": theme_item.get("preset_id") or "base",
        "logo_text": theme_item.get("logo_text"),
        "colors": _clean_color_layer(theme_item.get("colors")),
        "assets": configured_asset_kinds(theme_item.get("assets")),
        "product_overrides": overrides,
        "legacy_logo_url": str(theme_item.get("legacy_logo_url") or ""),
        "updated_at": theme_item.get("updated_at", ""),
    }
