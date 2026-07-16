from __future__ import annotations

"""Session-authenticated SaaS surface for business owners.

Wraps the existing tenant/pass core (app.b2b_routes) so a business owner can
sign up, log in and create real Wallet passes without ever seeing tenant
credentials: the tenant is resolved from the HttpOnly session cookie and the
integration API key is generated internally (only its hash is stored; a key
can be issued later via the creator-guarded rotate-key endpoint).
"""

import logging
import re
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator

from .auth import (
    check_signup_allowed,
    clear_session_cookie,
    create_session,
    delete_session,
    dummy_password_check,
    email_pointer_id,
    hash_password,
    require_account,
    session_context,
    set_session_cookie,
    signup_requires_invite,
    verify_password,
    SESSION_COOKIE,
)
from .b2b_catalog import UnknownProductError, get_product
from .b2b_models import B2BPassCreate
from .b2b_routes import _b2b_urls, create_pass_for_tenant, new_tenant_item
from .models import utc_now_iso
from .saas_ui import dashboard_page, login_page, pass_detail_page, passes_page, settings_page, signup_page

logger = logging.getLogger("datepass.saas")

router = APIRouter()

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _main():
    from . import main  # lazy: tests monkeypatch main.repo / main.wallet

    return main


def _clean_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL_PATTERN.match(email) or len(email) > 120:
        raise ValueError("email inválido")
    return email


class SignupPayload(BaseModel):
    owner_name: str = Field(min_length=2, max_length=80)
    business_name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    vertical: str = Field(default="loyalty", min_length=2, max_length=40)
    phone: str = Field(default="", max_length=30)
    website: str = Field(default="", max_length=160)
    brand_color: str = Field(default="", max_length=30)
    logo_url: str = Field(default="", max_length=300)
    invite_code: str = Field(default="", max_length=80)

    @field_validator("owner_name", "business_name", "vertical", "phone", "website", "brand_color", "logo_url")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        return _clean_email(value)


class LoginPayload(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        return _clean_email(value)


class BusinessUpdate(BaseModel):
    name: str = Field(default="", max_length=80)
    vertical: str = Field(default="", max_length=40)
    contact_email: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=30)
    website: str = Field(default="", max_length=160)
    brand_color: str = Field(default="", max_length=30)
    logo_url: str = Field(default="", max_length=300)

    @field_validator("*")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


def _public_account(account: dict) -> dict:
    """Session payload safe for the browser: no hashes, no tenant credentials."""
    user, tenant = account["user"], account["tenant"]
    return {
        "user": {"name": user.get("name"), "email": user.get("email")},
        "business": {
            "name": tenant.get("name"),
            "vertical": tenant.get("vertical"),
            "plan": tenant.get("plan", "starter"),
            "status": tenant.get("status"),
            "contact_email": tenant.get("contact_email"),
            "phone": tenant.get("phone", ""),
            "website": tenant.get("website", ""),
            "brand_color": tenant.get("brand_color", ""),
            "logo_url": tenant.get("logo_url", ""),
        },
    }


def _pass_summary(item: dict) -> dict:
    try:
        display_name = get_product(item.get("product_id", "")).display_name
    except UnknownProductError:
        display_name = item.get("product_id", "")
    fields = item.get("fields") or {}
    urls = _b2b_urls(item["id"], item.get("share_token", ""))
    return {
        "id": item["id"],
        "product_id": item.get("product_id"),
        "display_name": display_name,
        "holder": fields.get("member_name") or fields.get("attendee_name") or fields.get("recipient_name") or fields.get("offer") or "",
        "status": item.get("status"),
        "created_at": item.get("created_at", ""),
        "updated_at": item.get("updated_at", ""),
        **urls,
    }


def _tenant_passes(tenant_id: str) -> list[dict]:
    items = _main().repo.list_by_tenant(tenant_id)
    return sorted(items, key=lambda item: item.get("created_at", ""), reverse=True)


def _owned_pass(account: dict, pass_id: str) -> dict:
    item = _main().repo.get(pass_id)
    if not item or item.get("kind") != "b2b_pass" or item.get("tenant_id") != account["tenant"]["id"]:
        raise HTTPException(status_code=404, detail="Pase no encontrado")
    return item


# ---------------------------------------------------------------- auth API


@router.post("/api/auth/signup")
def signup(payload: SignupPayload):
    check_signup_allowed(payload.invite_code)
    main = _main()
    pointer_id = email_pointer_id(payload.email)
    if main.repo.get(pointer_id):
        raise HTTPException(status_code=409, detail="Ese email ya tiene una cuenta. Inicia sesión.")

    user_id = f"user-{uuid.uuid4()}"
    tenant, _api_key = new_tenant_item(
        payload.business_name,
        payload.vertical,
        contact_email=payload.email,
        owner_user_id=user_id,
        phone=payload.phone,
        website=payload.website,
        brand_color=payload.brand_color,
        logo_url=payload.logo_url,
        plan="starter",
    )
    del _api_key  # integration key is issued only via the rotate-key admin endpoint
    now = utc_now_iso()
    user = {
        "id": user_id,
        "kind": "user",
        "email": payload.email,
        "name": payload.owner_name,
        "password_hash": hash_password(payload.password),
        "tenant_id": tenant["id"],
        "status": "active",
        "created_at": now,
        "updated_at": now,
    }
    try:
        # pointer first: it is the uniqueness reservation for the email
        main.repo.create({"id": pointer_id, "kind": "user_email", "user_id": user_id, "created_at": now})
    except Exception as exc:  # conditional-create race on the same email
        raise HTTPException(status_code=409, detail="Ese email ya tiene una cuenta. Inicia sesión.") from exc
    main.repo.create(user)
    main.repo.create(tenant)
    token = create_session(main.repo, user)
    logger.info("SaaS signup", extra={"user_id": user_id, "tenant_id": tenant["id"]})
    response = JSONResponse(_public_account({"user": user, "tenant": tenant}))
    set_session_cookie(response, token)
    return response


@router.post("/api/auth/login")
def login(payload: LoginPayload):
    main = _main()
    pointer = main.repo.get(email_pointer_id(payload.email))
    user = main.repo.get(pointer["user_id"]) if pointer else None
    if not user or user.get("kind") != "user" or user.get("status") != "active":
        dummy_password_check(payload.password)
        raise HTTPException(status_code=401, detail="Email o contraseña incorrectos")
    if not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Email o contraseña incorrectos")
    tenant = main.repo.get(user.get("tenant_id", ""))
    if not tenant or tenant.get("kind") != "tenant" or tenant.get("status") != "active":
        raise HTTPException(status_code=403, detail="Tu negocio está desactivado. Contacta a soporte.")
    token = create_session(main.repo, user)
    response = JSONResponse(_public_account({"user": user, "tenant": tenant}))
    set_session_cookie(response, token)
    return response


@router.post("/api/auth/logout")
def logout(request: Request):
    delete_session(_main().repo, request.cookies.get(SESSION_COOKIE, ""))
    response = JSONResponse({"ok": True})
    clear_session_cookie(response)
    return response


@router.get("/api/auth/me")
def me(request: Request):
    return _public_account(require_account(request))


# ------------------------------------------------------------- SaaS API


@router.get("/api/dashboard")
def dashboard_data(request: Request):
    account = require_account(request)
    passes = _tenant_passes(account["tenant"]["id"])
    return {
        **_public_account(account),
        "stats": {
            "total": len(passes),
            "active": sum(1 for item in passes if item.get("status") == "active"),
        },
        "recent": [_pass_summary(item) for item in passes[:5]],
    }


@router.get("/api/my/passes")
def list_my_passes(request: Request):
    account = require_account(request)
    return {"passes": [_pass_summary(item) for item in _tenant_passes(account["tenant"]["id"])]}


@router.post("/api/my/passes")
def create_my_pass(payload: B2BPassCreate, request: Request):
    account = require_account(request)
    return create_pass_for_tenant(account["tenant"], payload)


@router.get("/api/my/passes/{pass_id}")
def get_my_pass(pass_id: str, request: Request):
    account = require_account(request)
    item = _owned_pass(account, pass_id)
    summary = _pass_summary(item)
    summary["fields"] = item.get("fields") or {}
    return summary


@router.get("/api/my/passes/{pass_id}/download")
def download_my_pass(pass_id: str, request: Request):
    account = require_account(request)
    item = _owned_pass(account, pass_id)
    if not item.get("pass_s3_key"):
        raise HTTPException(status_code=404, detail="Pase no encontrado")
    return RedirectResponse(_main().wallet.create_download_url(item["pass_s3_key"]), status_code=302)


@router.get("/api/my/business")
def get_my_business(request: Request):
    return _public_account(require_account(request))["business"]


@router.patch("/api/my/business")
def update_my_business(payload: BusinessUpdate, request: Request):
    account = require_account(request)
    updates = {key: value for key, value in payload.model_dump().items() if value}
    if payload.contact_email:
        try:
            updates["contact_email"] = _clean_email(payload.contact_email)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Email de contacto inválido") from exc
    if not updates:
        return _public_account(account)["business"]
    updated = _main().repo.update_fields(account["tenant"]["id"], updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Negocio no encontrado")
    return _public_account({"user": account["user"], "tenant": updated})["business"]


# ------------------------------------------------------------- SaaS pages


def _redirect_to_login() -> RedirectResponse:
    return RedirectResponse("/login", status_code=303)


@router.get("/signup", response_class=HTMLResponse)
def signup_view(request: Request):
    if session_context(request):
        return RedirectResponse("/dashboard", status_code=303)
    return signup_page(signup_requires_invite())


@router.get("/login", response_class=HTMLResponse)
def login_view(request: Request):
    if session_context(request):
        return RedirectResponse("/dashboard", status_code=303)
    return login_page()


@router.get("/logout")
def logout_view(request: Request):
    delete_session(_main().repo, request.cookies.get(SESSION_COOKIE, ""))
    response = _redirect_to_login()
    clear_session_cookie(response)
    return response


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_view(request: Request):
    account = session_context(request)
    if not account:
        return _redirect_to_login()
    passes = _tenant_passes(account["tenant"]["id"])
    stats = {"total": len(passes), "active": sum(1 for item in passes if item.get("status") == "active")}
    return HTMLResponse(dashboard_page(account, stats, [_pass_summary(item) for item in passes[:5]]))


@router.get("/passes", response_class=HTMLResponse)
def passes_view(request: Request):
    account = session_context(request)
    if not account:
        return _redirect_to_login()
    return HTMLResponse(passes_page(account, [_pass_summary(item) for item in _tenant_passes(account["tenant"]["id"])]))


@router.get("/passes/{pass_id}", response_class=HTMLResponse)
def pass_detail_view(pass_id: str, request: Request):
    account = session_context(request)
    if not account:
        return _redirect_to_login()
    item = _owned_pass(account, pass_id)
    summary = _pass_summary(item)
    return HTMLResponse(
        pass_detail_page(
            account,
            item,
            summary["display_name"],
            {
                "preview_url": summary["preview_url"],
                "pass_url": summary["pass_url"],
                "google_wallet_url": summary["google_wallet_url"],
            },
        )
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_view(request: Request):
    account = session_context(request)
    if not account:
        return _redirect_to_login()
    return HTMLResponse(settings_page(account))
