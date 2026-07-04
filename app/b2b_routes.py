from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse

from .b2b_catalog import UnknownProductError, get_product, product_options
from .b2b_models import B2BPassCreate, B2BPassResponse, B2BPassUpdate, TenantCreate, TenantCreateResponse
from .b2b_pass import validate_product_fields
from .b2b_preview import b2b_pass_preview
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
        raise HTTPException(status_code=401, detail="Invalid tenant credentials")
    if not hmac.compare_digest(_hash_key(x_tenant_key), tenant.get("api_key_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid tenant credentials")
    return tenant


def _b2b_urls(pass_id: str, share_token: str) -> dict[str, str]:
    base = _main().settings.api_base_url
    return {
        "pass_url": f"{base}/pass/{pass_id}",
        "preview_url": f"{base}/b2b/passes/{pass_id}/{share_token}",
    }


@router.get("/api/b2b/products")
def list_products():
    return {"products": product_options()}


@router.post("/api/b2b/tenants", response_model=TenantCreateResponse)
def create_tenant(
    payload: TenantCreate,
    x_datepass_creator_key: Annotated[str | None, Header()] = None,
):
    require_creator(x_datepass_creator_key)
    tenant_id = f"tenant-{uuid.uuid4()}"
    api_key = secrets.token_urlsafe(32)
    now = utc_now_iso()
    tenant = {
        "id": tenant_id,
        "kind": "tenant",
        "name": payload.name,
        "vertical": payload.vertical,
        "contact_email": payload.contact_email,
        "api_key_hash": _hash_key(api_key),
        "status": "active",
        "created_at": now,
        "updated_at": now,
    }
    _main().repo.create(tenant)
    logger.info("Tenant created", extra={"tenant_id": tenant_id})
    return {"tenant_id": tenant_id, "name": payload.name, "vertical": payload.vertical, "api_key": api_key}


@router.post("/api/b2b/passes", response_model=B2BPassResponse)
def create_b2b_pass(
    payload: B2BPassCreate,
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_tenant_key: Annotated[str | None, Header()] = None,
):
    tenant = require_tenant(x_tenant_id, x_tenant_key)
    try:
        product = get_product(payload.product_id)
        validate_product_fields(product, payload.fields)
    except (UnknownProductError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    main = _main()
    pass_id = str(uuid.uuid4())
    share_token = secrets.token_urlsafe(18)
    now = utc_now_iso()
    colors = payload.colors.model_dump(exclude_defaults=True) if payload.colors else {}
    item = {
        "id": pass_id,
        "kind": "b2b_pass",
        "tenant_id": tenant["id"],
        "tenant_name": tenant["name"],
        "product_id": product.product_id,
        "fields": payload.fields,
        "terms": payload.terms,
        "colors": {key: value for key, value in colors.items() if value},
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
        raise HTTPException(status_code=422, detail=str(exc)) from exc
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
    main = _main()
    item = main.repo.get(pass_id)
    if not item or item.get("kind") != "b2b_pass" or not hmac.compare_digest(item.get("share_token", ""), share_token):
        raise HTTPException(status_code=404, detail="Pass not found")
    product = get_product(item["product_id"])
    return b2b_pass_preview(item, product, _b2b_urls(pass_id, share_token)["pass_url"])
