from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from .b2b_catalog import UnknownProductError, get_product, product_options
from .b2b_demo import DEMO_PASSES, demo_gallery_page, demo_pass_item
from .b2b_models import B2BPassCreate, B2BPassResponse, B2BPassUpdate, TenantCreate, TenantCreateResponse
from .b2b_pass import validate_product_fields
from .b2b_preview import b2b_pass_preview
from .branding import get_or_create_brand_theme, get_theme, resolve_asset, resolve_tenant_brand_theme, resolve_theme
from .branding.assets import asset_kind_for_filename
from .models import utc_now_iso

logger = logging.getLogger("datepass.b2b")

router = APIRouter()


def _main():
    # Lazy import: main mounts this router, and tests monkeypatch main.repo /
    # main.wallet / main.get_wallet_secret, so resolve them at request time.
    from . import main

    return main


def _hash_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


_DUMMY_HASH = hashlib.sha256(b"datepass-dummy-tenant").hexdigest()


def _tokens_match(stored: str, provided: str) -> bool:
    return hmac.compare_digest(stored.encode("utf-8"), provided.encode("utf-8"))


def require_creator(x_datepass_creator_key: Annotated[str | None, Header()] = None) -> None:
    _main().creator_auth(x_datepass_creator_key)


def require_tenant(
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_tenant_key: Annotated[str | None, Header()] = None,
) -> dict:
    if not x_tenant_id or not x_tenant_key:
        raise HTTPException(status_code=401, detail="Tenant credentials required (X-Tenant-Id and X-Tenant-Key)")
    tenant = _main().repo.get(x_tenant_id)
    if not tenant or tenant.get("kind") != "tenant" or tenant.get("status") != "active":
        # dummy compare keeps timing flat for unknown vs known tenant ids
        hmac.compare_digest(_hash_key(x_tenant_key), _DUMMY_HASH)
        raise HTTPException(status_code=401, detail="Invalid tenant credentials")
    if not hmac.compare_digest(_hash_key(x_tenant_key), tenant.get("api_key_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid tenant credentials")
    return tenant


def _b2b_urls(pass_id: str, share_token: str) -> dict[str, str]:
    # B2B downloads never go through the legacy /pass/{id} route: the pass id
    # is printed in the QR/serial, so possession of the id alone must not be
    # enough to download a pass with member PII.
    base = _main().settings.api_base_url
    return {
        "pass_url": f"{base}/b2b/passes/{pass_id}/{share_token}/download",
        "preview_url": f"{base}/b2b/passes/{pass_id}/{share_token}",
    }


def _require_shared_pass(pass_id: str, share_token: str) -> dict:
    item = _main().repo.get(pass_id)
    if (
        not item
        or item.get("kind") != "b2b_pass"
        or item.get("status") != "active"
        or not _tokens_match(item.get("share_token", ""), share_token)
    ):
        raise HTTPException(status_code=404, detail="Pass not found")
    return item


@router.get("/api/b2b/products")
def list_products():
    return {"products": product_options()}


@router.get("/b2b/demo", response_class=HTMLResponse)
def b2b_demo_gallery():
    """Fixture-only gallery: no repository writes, no AWS, no signing."""
    return demo_gallery_page()


@router.get("/b2b/demo/{product_id}", response_class=HTMLResponse)
def b2b_demo_preview(product_id: str):
    if product_id not in DEMO_PASSES:
        raise HTTPException(status_code=404, detail="Demo product not found")
    return b2b_pass_preview(demo_pass_item(product_id), get_product(product_id), demo=True)


def new_tenant_item(name: str, vertical: str, contact_email: str = "", **profile: str) -> tuple[dict, str]:
    """Build a tenant item plus its one-time integration API key (only the hash is stored)."""
    api_key = secrets.token_urlsafe(32)
    now = utc_now_iso()
    tenant = {
        "id": f"tenant-{uuid.uuid4()}",
        "kind": "tenant",
        "name": name,
        "vertical": vertical,
        "contact_email": contact_email,
        "api_key_hash": _hash_key(api_key),
        "status": "active",
        "created_at": now,
        "updated_at": now,
        **profile,
    }
    return tenant, api_key


@router.post("/api/b2b/tenants", response_model=TenantCreateResponse)
def create_tenant(
    payload: TenantCreate,
    x_datepass_creator_key: Annotated[str | None, Header()] = None,
):
    require_creator(x_datepass_creator_key)
    tenant, api_key = new_tenant_item(payload.name, payload.vertical, payload.contact_email)
    _main().repo.create(tenant)
    logger.info("Tenant created", extra={"tenant_id": tenant["id"]})
    return {"tenant_id": tenant["id"], "name": payload.name, "vertical": payload.vertical, "api_key": api_key}


def create_pass_for_tenant(tenant: dict, payload: B2BPassCreate) -> dict:
    """Create, persist and sign a pass for an already-authenticated tenant.

    Shared core for the header-authenticated integration API and the SaaS
    session flow: callers are responsible for authenticating the tenant.
    """
    try:
        product = get_product(payload.product_id)
        validate_product_fields(product, payload.fields)
    except (UnknownProductError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    main = _main()
    pass_id = str(uuid.uuid4())
    share_token = secrets.token_urlsafe(18)
    now = utc_now_iso()
    legacy_colors = payload.colors.model_dump(exclude_defaults=True) if payload.colors else {}
    pass_branding = payload.branding.model_dump(exclude_none=True) if payload.branding else {}
    if legacy_colors and pass_branding.get("colors"):
        raise HTTPException(status_code=422, detail="Use either colors or branding.colors, not both")
    if legacy_colors:
        pass_branding["colors"] = legacy_colors
    if pass_branding.get("preset_id"):
        try:
            get_theme(pass_branding["preset_id"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # The tenant record is created lazily for pre-migration accounts. Every
    # new pass stores the final snapshot, so subsequent brand edits affect
    # future passes without silently changing previously issued identities.
    brand_theme = get_or_create_brand_theme(main.repo, tenant, now)
    try:
        resolved_brand = resolve_tenant_brand_theme(tenant, product, brand_theme, pass_branding)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    brand_snapshot = resolved_brand.snapshot()
    item = {
        "id": pass_id,
        "kind": "b2b_pass",
        "tenant_id": tenant["id"],
        "tenant_name": tenant["name"],
        "product_id": product.product_id,
        "theme_id": resolved_brand.preset.theme_id,
        "theme_version": resolved_brand.preset.version,
        "brand_theme_version": resolved_brand.tenant_theme_version,
        "brand_snapshot": brand_snapshot,
        "fields": payload.fields,
        "terms": payload.terms,
        # Kept for clients that inspect the legacy per-pass override field;
        # the builder uses brand_snapshot for new records.
        "colors": {key: value for key, value in (pass_branding.get("colors") or {}).items() if value},
        "barcode_message": payload.barcode_message,
        "expiration_date": payload.expiration_date,
        "relevant_date": payload.relevant_date,
        "share_token": share_token,
        "status": "active",
        "pass_s3_key": "",
        "created_at": now,
        "updated_at": now,
    }
    main.repo.create(item)
    try:
        pass_key = main.wallet.generate_and_store(item)
    except ValueError as exc:
        if hasattr(main.repo, "delete"):
            main.repo.delete(pass_id)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        if hasattr(main.repo, "delete"):
            main.repo.delete(pass_id)
        raise
    main.repo.set_pass_key(pass_id, pass_key)
    logger.info("B2B pass created", extra={"pass_id": pass_id, "tenant_id": tenant["id"], "product_id": product.product_id})
    urls = _b2b_urls(pass_id, share_token)
    return {
        "id": pass_id,
        "product_id": product.product_id,
        "tenant_id": tenant["id"],
        "serial_number": pass_id,
        **urls,
    }


@router.post("/api/b2b/passes", response_model=B2BPassResponse)
def create_b2b_pass(
    payload: B2BPassCreate,
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_tenant_key: Annotated[str | None, Header()] = None,
):
    tenant = require_tenant(x_tenant_id, x_tenant_key)
    return create_pass_for_tenant(tenant, payload)


@router.post("/api/b2b/tenants/{tenant_id}/rotate-key")
def rotate_tenant_key(
    tenant_id: str,
    x_datepass_creator_key: Annotated[str | None, Header()] = None,
):
    """Invalidate a tenant's integration API key and issue a fresh one.

    Creator/admin only. The previous key stops working immediately; the new
    key is returned exactly once (only its hash is stored).
    """
    require_creator(x_datepass_creator_key)
    main = _main()
    tenant = main.repo.get(tenant_id)
    if not tenant or tenant.get("kind") != "tenant":
        raise HTTPException(status_code=404, detail="Tenant not found")
    api_key = secrets.token_urlsafe(32)
    main.repo.update_fields(tenant_id, {"api_key_hash": _hash_key(api_key)})
    logger.info("Tenant API key rotated", extra={"tenant_id": tenant_id})
    return {"tenant_id": tenant_id, "api_key": api_key}


@router.post("/api/b2b/passes/{pass_id}/update", response_model=B2BPassResponse)
def update_b2b_pass(
    pass_id: str,
    payload: B2BPassUpdate,
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_tenant_key: Annotated[str | None, Header()] = None,
):
    tenant = require_tenant(x_tenant_id, x_tenant_key)
    main = _main()
    item = main.repo.get(pass_id)
    if not item or item.get("kind") != "b2b_pass" or item.get("tenant_id") != tenant["id"]:
        raise HTTPException(status_code=404, detail="Pass not found")

    merged_fields = {**item.get("fields", {}), **payload.fields}
    try:
        product = get_product(item["product_id"])
        validate_product_fields(product, merged_fields)
    except (UnknownProductError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    updates: dict = {"fields": merged_fields}
    if payload.expiration_date:
        updates["expiration_date"] = payload.expiration_date
    updated = main.repo.update_fields(pass_id, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Pass not found")
    pass_key = main.wallet.generate_and_store(updated)
    main.repo.set_pass_key(pass_id, pass_key)
    logger.info("B2B pass updated", extra={"pass_id": pass_id, "tenant_id": tenant["id"]})
    urls = _b2b_urls(pass_id, updated["share_token"])
    return {
        "id": pass_id,
        "product_id": updated["product_id"],
        "tenant_id": tenant["id"],
        "serial_number": pass_id,
        **urls,
    }


@router.get("/b2b/passes/{pass_id}/{share_token}", response_class=HTMLResponse)
def preview_b2b_pass(pass_id: str, share_token: str):
    item = _require_shared_pass(pass_id, share_token)
    try:
        product = get_product(item["product_id"])
    except UnknownProductError as exc:
        raise HTTPException(status_code=404, detail="Pass product is no longer available") from exc
    asset_base = f"{_main().settings.api_base_url}/b2b/passes/{pass_id}/{share_token}/assets"
    return b2b_pass_preview(item, product, _b2b_urls(pass_id, share_token)["pass_url"], asset_base_url=asset_base)


@router.get("/b2b/passes/{pass_id}/{share_token}/assets/{filename}")
def shared_b2b_brand_asset(pass_id: str, share_token: str, filename: str):
    if asset_kind_for_filename(filename) is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    item = _require_shared_pass(pass_id, share_token)
    try:
        product = get_product(item["product_id"])
    except UnknownProductError as exc:
        raise HTTPException(status_code=404, detail="Asset not found") from exc
    snapshot = item.get("brand_snapshot") if isinstance(item.get("brand_snapshot"), dict) else {}
    refs = snapshot.get("assets") if isinstance(snapshot.get("assets"), dict) else {}
    key = refs.get(filename)
    expected_prefix = f"brand-assets/{item.get('tenant_id', '')}/"
    payload: bytes | None = None
    if isinstance(key, str) and key.startswith(expected_prefix):
        try:
            payload = _main().wallet.get_object_bytes(key)
        except Exception:
            payload = None
    if payload is None:
        theme = resolve_theme(theme_id=snapshot.get("preset_id") or item.get("theme_id"), vertical=product.vertical)
        path = resolve_asset(theme, filename)
        payload = path.read_bytes() if path else None
    if payload is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    etag = hashlib.sha1(payload, usedforsecurity=False).hexdigest()
    return Response(payload, media_type="image/png", headers={"ETag": etag, "Cache-Control": "private, max-age=300"})


@router.get("/b2b/passes/{pass_id}/{share_token}/download")
def download_b2b_pass(pass_id: str, share_token: str):
    item = _require_shared_pass(pass_id, share_token)
    if not item.get("pass_s3_key"):
        raise HTTPException(status_code=404, detail="Pass not found")
    return RedirectResponse(_main().wallet.create_download_url(item["pass_s3_key"]), status_code=302)
