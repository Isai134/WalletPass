from __future__ import annotations

"""Authenticated tenant branding API, asset pipeline and dashboard page."""

import hashlib
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .auth import require_account, session_context
from .b2b_catalog import PRODUCTS, UnknownProductError, get_product, product_options
from .b2b_demo import DEMO_PASSES
from .b2b_models import BrandThemeUpdate
from .branding import (
    get_or_create_brand_theme,
    get_theme,
    list_themes,
    public_brand_theme,
    resolve_asset,
    resolve_tenant_brand_theme,
)
from .branding.assets import ASSET_KIND_FILES, BRAND_ASSET_KINDS, asset_kind_for_filename, normalize_brand_asset
from .branding_ui import branding_page
from .models import utc_now_iso

router = APIRouter()


def _main():
    from . import main

    return main


def _preset_payload() -> list[dict[str, Any]]:
    return [
        {
            "theme_id": theme.theme_id,
            "version": theme.version,
            "display_name": theme.display_name,
            "vertical": theme.vertical,
            "colors": {
                "background": theme.colors.background,
                "foreground": theme.colors.foreground,
                "label": theme.colors.label,
            },
            "color_variants": {
                product_id: {
                    "background": colors.background,
                    "foreground": colors.foreground,
                    "label": colors.label,
                }
                for product_id, colors in theme.color_variants.items()
            },
            "preview": {
                "accent": theme.preview.accent,
                "page_glow": theme.preview.page_glow,
                "glyph": theme.preview.glyph,
                "tagline": theme.preview.tagline,
            },
        }
        for theme in list_themes()
    ]


def _branding_payload(account: dict[str, Any], theme_item: dict[str, Any]) -> dict[str, Any]:
    return {
        "theme": public_brand_theme(theme_item),
        "business_name": account["tenant"].get("name", ""),
        "tenant_vertical": account["tenant"].get("vertical", ""),
        "presets": _preset_payload(),
        "products": product_options(),
        "examples": {product_id: fixture.get("fields", {}) for product_id, fixture in DEMO_PASSES.items()},
    }


def _theme_for_account(account: dict[str, Any]) -> dict[str, Any]:
    return get_or_create_brand_theme(_main().repo, account["tenant"], utc_now_iso())


def _expect_version(theme_item: dict[str, Any], expected: int) -> None:
    current = int(theme_item.get("version") or 1)
    if current != expected:
        raise HTTPException(
            status_code=409,
            detail=f"La identidad cambió en otra pestaña (versión actual: {current}). Recarga antes de guardar.",
        )


def _save_theme(theme_item: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    repo = _main().repo
    expected_version = int(theme_item.get("version") or 1)
    if hasattr(repo, "update_fields_if_version"):
        updated = repo.update_fields_if_version(theme_item["id"], updates, expected_version)
    else:  # lightweight test/in-memory repository compatibility
        updated = repo.update_fields(theme_item["id"], updates)
    if not updated:
        latest = repo.get(theme_item["id"])
        if latest:
            raise HTTPException(status_code=409, detail="La identidad cambió en otra pestaña. Recarga antes de guardar.")
        raise HTTPException(status_code=404, detail="Identidad de marca no encontrada")
    return updated


def _clean_scope_model(scope: Any, existing_scope: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "preset_id": scope.preset_id,
        "logo_text": scope.logo_text,
        "colors": scope.colors.model_dump(exclude_none=True),
    }
    for preserved in ("assets", "asset_metadata"):
        if existing_scope.get(preserved):
            result[preserved] = existing_scope[preserved]
    return result


@router.get("/api/b2b/branding/presets")
def branding_presets():
    """Public, cacheable static presets for API clients and future frontends."""
    return {"presets": _preset_payload()}


@router.get("/api/my/branding")
def get_my_branding(request: Request):
    account = require_account(request)
    return _branding_payload(account, _theme_for_account(account))


@router.put("/api/my/branding")
def update_my_branding(payload: BrandThemeUpdate, request: Request):
    account = require_account(request)
    tenant = account["tenant"]
    current = _theme_for_account(account)
    _expect_version(current, payload.version)
    try:
        get_theme(payload.preset_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing_overrides = current.get("product_overrides") or {}
    next_overrides: dict[str, dict[str, Any]] = {}
    for product_id, scope in payload.product_overrides.items():
        try:
            get_product(product_id)
            if scope.preset_id:
                get_theme(scope.preset_id)
        except (UnknownProductError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        next_overrides[product_id] = _clean_scope_model(scope, existing_overrides.get(product_id, {}))

    # PUT replaces editable fields, but omitted asset-only scopes survive;
    # assets have a dedicated DELETE operation and old issued snapshots may
    # still reference their immutable S3 objects.
    for product_id, old_scope in existing_overrides.items():
        if product_id in next_overrides or not isinstance(old_scope, dict) or not old_scope.get("assets"):
            continue
        next_overrides[product_id] = {
            "preset_id": None,
            "logo_text": None,
            "colors": {},
            "assets": old_scope["assets"],
            "asset_metadata": old_scope.get("asset_metadata", {}),
        }

    now = utc_now_iso()
    candidate = {
        **current,
        "preset_id": payload.preset_id,
        "logo_text": payload.logo_text,
        "colors": payload.colors.model_dump(exclude_none=True),
        "product_overrides": next_overrides,
        "version": payload.version + 1,
        "updated_at": now,
    }
    try:
        # Validate every catalog product against the final cascade, including
        # contrast after partial overrides and per-product preset variants.
        for product in PRODUCTS:
            resolve_tenant_brand_theme(tenant, product, candidate, strict_config=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    updated = _save_theme(
        current,
        {
            "preset_id": candidate["preset_id"],
            "logo_text": candidate["logo_text"],
            "colors": candidate["colors"],
            "product_overrides": candidate["product_overrides"],
            "version": candidate["version"],
            "updated_at": now,
        },
    )
    return _branding_payload(account, updated)


def _product_or_default(tenant: dict[str, Any], product_id: str) -> Any:
    if product_id:
        try:
            return get_product(product_id)
        except UnknownProductError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return next((product for product in PRODUCTS if product.vertical == tenant.get("vertical")), PRODUCTS[0])


@router.post("/api/my/branding/assets/{kind}")
async def upload_my_brand_asset(
    kind: str,
    request: Request,
    file: UploadFile = File(...),
    expected_version: int = Form(..., ge=1),
    product_id: str = Form(default=""),
):
    if kind not in BRAND_ASSET_KINDS:
        raise HTTPException(status_code=404, detail="Tipo de asset no compatible")
    account = require_account(request)
    tenant = account["tenant"]
    current = _theme_for_account(account)
    _expect_version(current, expected_version)
    product = _product_or_default(tenant, product_id) if product_id else None
    data = await file.read(8 * 1024 * 1024 + 1)
    try:
        normalized = normalize_brand_asset(kind, data, file.filename or "asset")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    scope_name = f"product-{product.product_id}" if product else "tenant"
    refs = _main().wallet.store_brand_assets(tenant["id"], scope_name, normalized)
    now = utc_now_iso()
    metadata = {"source_name": file.filename or "asset", "updated_at": now}
    if product:
        overrides = dict(current.get("product_overrides") or {})
        scope = dict(overrides.get(product.product_id) or {})
        scope["assets"] = {**(scope.get("assets") or {}), **refs}
        scope["asset_metadata"] = {**(scope.get("asset_metadata") or {}), kind: metadata}
        overrides[product.product_id] = scope
        updates = {"product_overrides": overrides}
    else:
        updates = {
            "assets": {**(current.get("assets") or {}), **refs},
            "asset_metadata": {**(current.get("asset_metadata") or {}), kind: metadata},
        }
    updates.update({"version": expected_version + 1, "updated_at": now})
    updated = _save_theme(current, updates)
    return _branding_payload(account, updated)


@router.delete("/api/my/branding/assets/{kind}")
def delete_my_brand_asset(
    kind: str,
    request: Request,
    expected_version: int = Query(..., ge=1),
    product_id: str = Query(default=""),
):
    if kind not in BRAND_ASSET_KINDS:
        raise HTTPException(status_code=404, detail="Tipo de asset no compatible")
    account = require_account(request)
    current = _theme_for_account(account)
    _expect_version(current, expected_version)
    product = _product_or_default(account["tenant"], product_id) if product_id else None
    filenames = set(ASSET_KIND_FILES[kind])
    now = utc_now_iso()
    if product:
        overrides = dict(current.get("product_overrides") or {})
        scope = dict(overrides.get(product.product_id) or {})
        scope["assets"] = {name: ref for name, ref in (scope.get("assets") or {}).items() if name not in filenames}
        metadata = dict(scope.get("asset_metadata") or {})
        metadata.pop(kind, None)
        scope["asset_metadata"] = metadata
        overrides[product.product_id] = scope
        updates = {"product_overrides": overrides}
    else:
        metadata = dict(current.get("asset_metadata") or {})
        metadata.pop(kind, None)
        updates = {
            "assets": {name: ref for name, ref in (current.get("assets") or {}).items() if name not in filenames},
            "asset_metadata": metadata,
        }
    # Physical objects remain immutable because old pass snapshots can still
    # reference them. A future retention job can garbage-collect unreachable keys.
    updates.update({"version": expected_version + 1, "updated_at": now})
    updated = _save_theme(current, updates)
    return _branding_payload(account, updated)


@router.get("/api/my/branding/assets/{filename}")
def get_my_brand_asset(
    filename: str,
    request: Request,
    product_id: str = Query(default=""),
    preview_preset_id: str = Query(default=""),
):
    if asset_kind_for_filename(filename) is None:
        raise HTTPException(status_code=404, detail="Asset no encontrado")
    account = require_account(request)
    tenant = account["tenant"]
    product = _product_or_default(tenant, product_id)
    current = _theme_for_account(account)
    resolved = resolve_tenant_brand_theme(tenant, product, current)
    key = resolved.asset_refs.get(filename)
    payload: bytes | None = None
    if key:
        try:
            payload = _main().wallet.get_object_bytes(key)
        except Exception:
            payload = None
    preset = resolved.preset
    if payload is None and preview_preset_id:
        try:
            preset = get_theme(preview_preset_id)
        except ValueError:
            pass
    if payload is None:
        path = resolve_asset(preset, filename)
        payload = path.read_bytes() if path else None
    if payload is None:
        raise HTTPException(status_code=404, detail="Asset no encontrado")
    etag = hashlib.sha1(payload, usedforsecurity=False).hexdigest()
    return Response(payload, media_type="image/png", headers={"ETag": etag, "Cache-Control": "private, max-age=60"})


@router.get("/branding", response_class=HTMLResponse)
def branding_view(request: Request):
    account = session_context(request)
    if not account:
        return RedirectResponse("/login", status_code=303)
    return HTMLResponse(branding_page(account, _branding_payload(account, _theme_for_account(account))))
