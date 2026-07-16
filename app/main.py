from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

import boto3

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from mangum import Mangum

from .config import get_settings, get_wallet_secret
from .datepass_templates import get_template, template_options
from .models import DatePassCreateResponse, DatePassPlan, DatePassStatus, InviteCreate, InviteResponse, InvitationStatus, MemoryResponse, utc_now_iso
from .photos import PHOTO_MAX_BYTES, build_completed_share_image, build_wallet_photo_assets, validate_photo
from .repository import InvitationRepository
from .b2b_catalog import product_options
from .create_page import create_hub_page
from .templates import admin_memory_form, completed_form, completed_preview, creator_status_page, datepass_public_page, demo_checkout_page, memory_preview, page
from .wallet_pass import WalletPassService
from .google_wallet import GoogleWalletError, GoogleWalletService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("datepass")

settings = get_settings()

app = FastAPI(title="DatePass", version="1.0.0", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-DatePass-Creator-Key", "X-Tenant-Id", "X-Tenant-Key"],
)

repo = InvitationRepository()
wallet = WalletPassService()
google_wallet = GoogleWalletService()


def sync_google_wallet(item: dict) -> None:
    """Keep an already-saved Google pass current without breaking Apple flows."""
    if not google_wallet.enabled:
        return
    try:
        google_wallet.sync(item)
    except Exception:
        logger.exception("Unable to sync Google Wallet pass", extra={"pass_id": item.get("id")})

from .b2b_routes import router as b2b_router  # noqa: E402  (needs app + repo/wallet defined)
from .saas_routes import router as saas_router  # noqa: E402

app.include_router(b2b_router)
app.include_router(saas_router)


def creator_auth(x_datepass_creator_key: Annotated[str | None, Header()] = None) -> None:
    expected = hashlib.sha256(get_wallet_secret()["creator_api_key"].encode("utf-8")).hexdigest()
    provided = hashlib.sha256((x_datepass_creator_key or "").encode("utf-8")).hexdigest()
    if not x_datepass_creator_key or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid creator key. Verify that X-DatePass-Creator-Key contains the real key, not a documentation placeholder.")


def require_invitation(invitation_id: str):
    invitation = repo.get(invitation_id)
    # B2B items are never reachable through the legacy public routes; their
    # own routes enforce tenant/share-token auth.
    if not invitation or invitation.get("kind") in {"tenant", "b2b_pass"}:
        raise HTTPException(status_code=404, detail="Invitation not found")
    return invitation


def urls(invitation_id: str) -> dict[str, str]:
    return {
        "pass_url": f"{settings.api_base_url}/pass/{invitation_id}",
        "accept_url": f"{settings.api_base_url}/accept/{invitation_id}",
        "decline_url": f"{settings.api_base_url}/decline/{invitation_id}",
        "status_url": f"{settings.api_base_url}/status/{invitation_id}",
        "google_wallet_url": f"{settings.api_base_url}/google-wallet/{invitation_id}",
    }


def memory_urls(memory_id: str) -> dict[str, str]:
    return {
        "pass_url": f"{settings.api_base_url}/pass/{memory_id}",
        "status_url": f"{settings.api_base_url}/status/{memory_id}",
        "preview_url": f"{settings.api_base_url}/memories/{memory_id}/preview",
        "google_wallet_url": f"{settings.api_base_url}/google-wallet/{memory_id}",
    }


def datepass_urls(datepass_id: str, recipient_token: str, creator_token: str) -> dict[str, str]:
    return {
        "public_url": f"{settings.api_base_url}/d/{datepass_id}/{recipient_token}",
        "manage_url": f"{settings.api_base_url}/manage/{datepass_id}/{creator_token}",
        "pass_url": f"{settings.api_base_url}/pass/{datepass_id}",
        "checkout_url": f"{settings.api_base_url}/checkout/demo/{datepass_id}/{creator_token}",
        "complete_url": f"{settings.api_base_url}/complete/{datepass_id}/{recipient_token}",
        "completed_url": f"{settings.api_base_url}/completed/{datepass_id}/{recipient_token}",
        "share_image_url": f"{settings.api_base_url}/completed/{datepass_id}/{recipient_token}/share.png",
        "google_wallet_url": f"{settings.api_base_url}/google-wallet/{datepass_id}",
    }


def parse_memory_date(value: str) -> str:
    raw_value = value.strip()
    if not raw_value:
        raise HTTPException(status_code=422, detail="Date is required")
    normalized = raw_value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid date") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=ZoneInfo("America/Monterrey"))
    return parsed.isoformat()


def public_token() -> str:
    return secrets.token_urlsafe(18)


def template_payload(template_id: str | None) -> dict[str, str]:
    template = get_template(template_id)
    return {
        "id": template.id,
        "name": template.name,
        "mood": template.mood,
        "accent": template.accent,
    }


def require_public_datepass(datepass_id: str, recipient_token: str) -> dict:
    datepass = require_invitation(datepass_id)
    if datepass.get("kind") != "datepass" or not hmac.compare_digest(datepass.get("recipient_token", ""), recipient_token):
        raise HTTPException(status_code=404, detail="DatePass not found")
    return datepass


def require_creator_datepass(datepass_id: str, creator_token: str) -> dict:
    datepass = require_invitation(datepass_id)
    if datepass.get("kind") != "datepass" or not hmac.compare_digest(datepass.get("creator_token", ""), creator_token):
        raise HTTPException(status_code=404, detail="DatePass not found")
    return datepass


def dynamic_ready(datepass: dict) -> bool:
    raw_date = str(datepass.get("invitation_date", "")).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw_date)
    except ValueError:
        return False
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=ZoneInfo("America/Monterrey"))
    return parsed.date() <= datetime.now(parsed.tzinfo).date()


def publish_response_event(invitation: dict) -> None:
    if not settings.event_bus_name:
        return
    try:
        client = boto3.client("events", region_name=settings.aws_region)
        client.put_events(Entries=[{
            "Source": "datepass.invitation",
            "DetailType": "InvitationResponded",
            "Detail": json.dumps({
                "id": invitation["id"],
                "recipient_name": invitation["recipient_name"],
                "status": invitation["status"],
                "updated_at": invitation["updated_at"],
            }),
            "EventBusName": settings.event_bus_name,
        }])
    except Exception:
        logger.exception("Unable to publish response event", extra={"invitation_id": invitation["id"]})


def publish_datepass_event(detail_type: str, datepass: dict) -> None:
    if not settings.event_bus_name:
        return
    try:
        client = boto3.client("events", region_name=settings.aws_region)
        client.put_events(Entries=[{
            "Source": "datepass.workflow",
            "DetailType": detail_type,
            "Detail": json.dumps({
                "id": datepass["id"],
                "recipient_name": datepass["recipient_name"],
                "creator_contact": datepass.get("creator_contact", ""),
                "status": datepass["status"],
                "updated_at": datepass["updated_at"],
            }),
            "EventBusName": settings.event_bus_name,
        }])
    except Exception:
        logger.exception("Unable to publish DatePass event", extra={"datepass_id": datepass["id"], "detail_type": detail_type})


@app.get("/health")
def health():
    return {"ok": True, "service": "datepass"}


@app.get("/assets/google-wallet/logo.png")
def google_wallet_logo():
    return Response(
        content=(Path(__file__).parent / "assets" / "logo@2x.png").read_bytes(),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/create", response_class=HTMLResponse)
def create_datepass_form(request: Request = None):
    from .auth import session_context

    return create_hub_page(template_options(), product_options(), account=session_context(request))


@app.post("/api/datepasses", response_model=DatePassCreateResponse)
def create_datepass(
    template_id: Annotated[str, Form(..., min_length=1, max_length=40)],
    creator_name: Annotated[str, Form(..., min_length=1, max_length=80)],
    recipient_name: Annotated[str, Form(..., min_length=1, max_length=80)],
    date: Annotated[str, Form(...)],
    place: Annotated[str, Form(..., min_length=1, max_length=140)],
    message: Annotated[str, Form(..., min_length=1, max_length=600)],
    creator_contact: Annotated[str, Form(max_length=120)] = "",
    plan: Annotated[str, Form()] = DatePassPlan.free.value,
):
    try:
        selected_plan = DatePassPlan(plan)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid plan") from exc

    datepass_id = str(uuid.uuid4())
    recipient_token = public_token()
    creator_token = public_token()
    now = utc_now_iso()
    status = DatePassStatus.pending_payment if selected_plan == DatePassPlan.paid else DatePassStatus.pending_response
    template = get_template(template_id)
    datepass = {
        "id": datepass_id,
        "kind": "datepass",
        "template_id": template.id,
        "template_name": template.name,
        "template_accent": template.accent,
        "creator_name": creator_name.strip(),
        "creator_contact": creator_contact.strip(),
        "recipient_name": recipient_name.strip(),
        "invitation_date": parse_memory_date(date),
        "place": place.strip(),
        "message": message.strip(),
        "plan": selected_plan.value,
        "payment_status": "required" if selected_plan == DatePassPlan.paid else "free",
        "status": status.value,
        "recipient_token": recipient_token,
        "creator_token": creator_token,
        "pass_s3_key": "",
        "photo_s3_keys": [],
        "created_at": now,
        "updated_at": now,
        "accepted_at": "",
        "declined_at": "",
        "completed_at": "",
    }
    repo.create(datepass)
    pass_key = wallet.generate_and_store(datepass)
    repo.set_pass_key(datepass_id, pass_key)
    sync_google_wallet(datepass)
    logger.info("DatePass created", extra={"datepass_id": datepass_id, "plan": selected_plan.value})
    response_urls = datepass_urls(datepass_id, recipient_token, creator_token)
    return {
        "id": datepass_id,
        "status": status.value,
        "plan": selected_plan.value,
        "public_url": response_urls["public_url"],
        "manage_url": response_urls["manage_url"],
        "pass_url": response_urls["pass_url"],
        "google_wallet_url": response_urls["google_wallet_url"],
        "checkout_url": response_urls["checkout_url"] if selected_plan == DatePassPlan.paid else None,
    }


@app.post("/invite", response_model=InviteResponse, dependencies=[Depends(creator_auth)])
def create_invite(payload: InviteCreate):
    invitation_id = str(uuid.uuid4())
    now = utc_now_iso()
    invitation = {
        "id": invitation_id,
        "recipient_name": payload.recipient_name,
        "invitation_date": payload.date.isoformat(),
        "place": payload.place,
        "message": payload.message,
        "status": InvitationStatus.pending.value,
        "pass_s3_key": "",
        "created_at": now,
        "updated_at": now,
        "accepted_at": "",
        "declined_at": "",
    }
    repo.create(invitation)
    pass_key = wallet.generate_and_store(invitation)
    repo.set_pass_key(invitation_id, pass_key)
    sync_google_wallet(invitation)
    logger.info("Invitation created", extra={"invitation_id": invitation_id})
    return {"id": invitation_id, "status": invitation["status"], **urls(invitation_id)}


@app.get("/admin/memories/new", response_class=HTMLResponse)
def new_memory_form():
    return admin_memory_form()


@app.post("/memories", response_model=MemoryResponse, dependencies=[Depends(creator_auth)])
async def create_memory(
    recipient_name: Annotated[str, Form(..., min_length=1, max_length=80)],
    title: Annotated[str, Form(..., min_length=1, max_length=80)],
    date: Annotated[str, Form(...)],
    place: Annotated[str, Form(..., min_length=1, max_length=140)],
    message: Annotated[str, Form(..., min_length=1, max_length=600)],
    memory_number: Annotated[int, Form(..., ge=1, le=999)],
    theme: Annotated[str, Form()] = "midnight-romance",
    photo: Annotated[UploadFile | None, File()] = None,
):
    if photo is None:
        raise HTTPException(status_code=422, detail="Photo file is required")
    photo_data = await photo.read(PHOTO_MAX_BYTES + 1)
    try:
        validated_photo = validate_photo(photo_data, photo.filename)
        wallet_photo_assets = build_wallet_photo_assets(validated_photo.data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    memory_id = str(uuid.uuid4())
    now = utc_now_iso()
    memory = {
        "id": memory_id,
        "kind": "memory",
        "partner_name": recipient_name.strip(),
        "memory_date": parse_memory_date(date),
        "place": place.strip(),
        "story": message.strip(),
        "title": title.strip(),
        "memory_number": memory_number,
        "theme": theme.strip() or "midnight-romance",
        "status": "saved",
        "pass_s3_key": "",
        "photo_s3_key": "",
        "photo_content_type": validated_photo.content_type,
        "photo_filename": validated_photo.filename,
        "created_at": now,
        "updated_at": now,
    }
    memory_for_pass = {**memory, "photo_assets": wallet_photo_assets}
    try:
        photo_key = wallet.store_memory_photo(memory_id, validated_photo.data, validated_photo.extension, validated_photo.content_type)
        pass_key = wallet.generate_and_store(memory_for_pass)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    memory["photo_s3_key"] = photo_key
    memory["pass_s3_key"] = pass_key
    repo.create(memory)
    sync_google_wallet(memory)
    logger.info("Memory created", extra={"memory_id": memory_id})
    return {"id": memory_id, "serial_number": memory_id, **memory_urls(memory_id)}


@app.get("/pass/{invitation_id}")
def get_pass(invitation_id: str):
    invitation = require_invitation(invitation_id)
    return RedirectResponse(wallet.create_download_url(invitation["pass_s3_key"]), status_code=302)


@app.get("/google-wallet/{invitation_id}")
def add_to_google_wallet(invitation_id: str):
    invitation = require_invitation(invitation_id)
    try:
        return RedirectResponse(google_wallet.create_save_url(invitation), status_code=302)
    except Exception as exc:
        logger.exception("Unable to create Google Wallet link", extra={"invitation_id": invitation_id})
        message = str(exc) if isinstance(exc, GoogleWalletError) else "Google Wallet is temporarily unavailable"
        raise HTTPException(status_code=502, detail=message) from exc


@app.get("/memories/{memory_id}/preview", response_class=HTMLResponse)
def preview_memory(memory_id: str):
    memory = require_invitation(memory_id)
    if memory.get("kind") != "memory":
        raise HTTPException(status_code=404, detail="Memory not found")
    if not memory.get("photo_s3_key"):
        raise HTTPException(status_code=404, detail="Memory photo not found")
    pass_url = memory_urls(memory_id)["pass_url"]
    photo_url = wallet.create_photo_url(memory["photo_s3_key"])
    return memory_preview(memory, photo_url, pass_url, memory_urls(memory_id)["google_wallet_url"])


@app.get("/d/{datepass_id}/{recipient_token}", response_class=HTMLResponse)
def public_datepass(datepass_id: str, recipient_token: str):
    datepass = require_public_datepass(datepass_id, recipient_token)
    link_set = datepass_urls(datepass_id, recipient_token, datepass["creator_token"])
    return datepass_public_page(
        datepass,
        template_payload(datepass.get("template_id")),
        f"{settings.api_base_url}/api/datepasses/{datepass_id}/respond",
        link_set["pass_url"],
        link_set["google_wallet_url"],
        link_set["complete_url"],
        dynamic_ready(datepass),
    )


@app.post("/api/datepasses/{datepass_id}/respond", response_class=HTMLResponse)
def respond_datepass(
    datepass_id: str,
    action: Annotated[str, Form()],
    recipient_token: Annotated[str, Form()],
    proposed_date: Annotated[str, Form()] = "",
    proposed_place: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
):
    datepass = require_public_datepass(datepass_id, recipient_token)
    if datepass["status"] == DatePassStatus.pending_payment.value:
        raise HTTPException(status_code=409, detail="DatePass is waiting for payment")
    now = utc_now_iso()
    if action == "accept":
        updates = {
            "status": DatePassStatus.accepted.value,
            "accepted_at": now,
            "declined_at": "",
        }
        detail_type = "DatePassAccepted"
    elif action == "decline":
        updates = {
            "status": DatePassStatus.declined.value,
            "declined_at": now,
        }
        detail_type = "DatePassDeclined"
    elif action == "propose":
        proposed_at = parse_memory_date(proposed_date) if proposed_date.strip() else ""
        updates = {
            "status": DatePassStatus.change_requested.value,
            "change_request": {
                "proposed_date": proposed_at,
                "proposed_place": proposed_place.strip(),
                "note": note.strip(),
                "created_at": now,
            },
        }
        detail_type = "DatePassChangeRequested"
    else:
        raise HTTPException(status_code=422, detail="Invalid action")

    updated = repo.update_fields(datepass_id, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="DatePass not found")
    pass_key = wallet.generate_and_store(updated)
    repo.set_pass_key(datepass_id, pass_key)
    sync_google_wallet(updated)
    publish_datepass_event(detail_type, updated)
    logger.info("DatePass response recorded", extra={"datepass_id": datepass_id, "action": action})
    return RedirectResponse(datepass_urls(datepass_id, recipient_token, updated["creator_token"])["public_url"], status_code=303)


@app.get("/manage/{datepass_id}/{creator_token}", response_class=HTMLResponse)
def manage_datepass(datepass_id: str, creator_token: str):
    datepass = require_creator_datepass(datepass_id, creator_token)
    link_set = datepass_urls(datepass_id, datepass["recipient_token"], creator_token)
    checkout_url = link_set["checkout_url"] if datepass["status"] == DatePassStatus.pending_payment.value else None
    completed_url = link_set["completed_url"] if datepass["status"] == DatePassStatus.completed.value else None
    return creator_status_page(
        datepass,
        template_payload(datepass.get("template_id")),
        link_set["public_url"],
        link_set["pass_url"],
        link_set["google_wallet_url"],
        checkout_url,
        link_set["complete_url"],
        completed_url,
    )


@app.get("/checkout/demo/{datepass_id}/{creator_token}", response_class=HTMLResponse)
def demo_checkout(datepass_id: str, creator_token: str):
    datepass = require_creator_datepass(datepass_id, creator_token)
    return demo_checkout_page(datepass, f"{settings.api_base_url}/api/datepasses/{datepass_id}/payment/demo", creator_token)


@app.post("/api/datepasses/{datepass_id}/payment/demo", response_class=HTMLResponse)
def mark_demo_payment(datepass_id: str, creator_token: Annotated[str, Form()]):
    datepass = require_creator_datepass(datepass_id, creator_token)
    next_status = DatePassStatus.pending_response.value if datepass["status"] == DatePassStatus.pending_payment.value else datepass["status"]
    updated = repo.update_fields(datepass_id, {"status": next_status, "payment_status": "paid_demo", "paid_at": utc_now_iso()})
    if not updated:
        raise HTTPException(status_code=404, detail="DatePass not found")
    pass_key = wallet.generate_and_store(updated)
    repo.set_pass_key(datepass_id, pass_key)
    sync_google_wallet(updated)
    publish_datepass_event("DatePassPaymentDemoActivated", updated)
    return RedirectResponse(datepass_urls(datepass_id, updated["recipient_token"], creator_token)["manage_url"], status_code=303)


@app.get("/complete/{datepass_id}/{recipient_token}", response_class=HTMLResponse)
def complete_datepass_form(datepass_id: str, recipient_token: str):
    datepass = require_public_datepass(datepass_id, recipient_token)
    if datepass["status"] == DatePassStatus.completed.value:
        return RedirectResponse(datepass_urls(datepass_id, recipient_token, datepass["creator_token"])["completed_url"], status_code=303)
    if datepass["status"] != DatePassStatus.accepted.value:
        raise HTTPException(status_code=409, detail="DatePass must be accepted before completion")
    return completed_form(datepass, f"{settings.api_base_url}/api/datepasses/{datepass_id}/complete")


@app.post("/api/datepasses/{datepass_id}/complete")
async def complete_datepass(
    datepass_id: str,
    request: Request,
    recipient_token: Annotated[str, Form()],
    title: Annotated[str, Form(..., min_length=1, max_length=80)],
    message: Annotated[str, Form(..., min_length=1, max_length=600)],
    photo1: Annotated[UploadFile | None, File()] = None,
    photo2: Annotated[UploadFile | None, File()] = None,
    photo3: Annotated[UploadFile | None, File()] = None,
):
    datepass = require_public_datepass(datepass_id, recipient_token)
    if datepass["status"] not in {DatePassStatus.accepted.value, DatePassStatus.completed.value}:
        raise HTTPException(status_code=409, detail="DatePass must be accepted before completion")

    validated_photos = []
    for upload in [photo1, photo2, photo3]:
        if upload is None or not upload.filename:
            continue
        photo_data = await upload.read(PHOTO_MAX_BYTES + 1)
        if not photo_data:
            continue
        try:
            validated_photos.append(validate_photo(photo_data, upload.filename))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not validated_photos:
        raise HTTPException(status_code=422, detail="At least one photo is required")

    try:
        wallet_photo_assets = build_wallet_photo_assets(validated_photos[0].data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    photo_keys = []
    photo_metadata = []
    for index, photo in enumerate(validated_photos, start=1):
        photo_key = wallet.store_datepass_photo(datepass_id, index, photo.data, photo.extension, photo.content_type)
        photo_keys.append(photo_key)
        photo_metadata.append({
            "key": photo_key,
            "content_type": photo.content_type,
            "filename": photo.filename,
        })

    updates = {
        "status": DatePassStatus.completed.value,
        "completed_at": utc_now_iso(),
        "completed_title": title.strip(),
        "completed_message": message.strip(),
        "photo_s3_keys": photo_keys,
        "photo_metadata": photo_metadata,
    }
    updated = repo.update_fields(datepass_id, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="DatePass not found")
    pass_key = wallet.generate_and_store({**updated, "photo_assets": wallet_photo_assets})
    repo.set_pass_key(datepass_id, pass_key)
    sync_google_wallet(updated)
    publish_datepass_event("DatePassCompleted", updated)
    link_set = datepass_urls(datepass_id, recipient_token, updated["creator_token"])
    if "text/html" in request.headers.get("accept", ""):
        return RedirectResponse(link_set["completed_url"], status_code=303)
    return {
        "id": datepass_id,
        "status": DatePassStatus.completed.value,
        "pass_url": link_set["pass_url"],
        "google_wallet_url": link_set["google_wallet_url"],
        "completed_url": link_set["completed_url"],
        "share_image_url": link_set["share_image_url"],
    }


@app.get("/completed/{datepass_id}/{recipient_token}", response_class=HTMLResponse)
def view_completed_datepass(datepass_id: str, recipient_token: str):
    datepass = require_public_datepass(datepass_id, recipient_token)
    if datepass["status"] != DatePassStatus.completed.value:
        raise HTTPException(status_code=404, detail="DatePass Completed not found")
    link_set = datepass_urls(datepass_id, recipient_token, datepass["creator_token"])
    photo_urls = [wallet.create_photo_url(key) for key in datepass.get("photo_s3_keys", [])[:3]]
    return completed_preview(
        datepass, photo_urls, link_set["pass_url"], link_set["google_wallet_url"], link_set["share_image_url"]
    )


@app.get("/completed/{datepass_id}/{recipient_token}/share.png")
def completed_share_image(datepass_id: str, recipient_token: str):
    datepass = require_public_datepass(datepass_id, recipient_token)
    if datepass["status"] != DatePassStatus.completed.value:
        raise HTTPException(status_code=404, detail="DatePass Completed not found")
    first_photo_key = next(iter(datepass.get("photo_s3_keys", [])), "")
    photo_data = wallet.get_object_bytes(first_photo_key) if first_photo_key else None
    return Response(
        content=build_completed_share_image(datepass, photo_data),
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="datepass-{datepass_id}.png"'},
    )


@app.get("/accept/{invitation_id}", response_class=HTMLResponse)
def accept_page(invitation_id: str):
    invitation = require_invitation(invitation_id)
    if invitation["status"] == InvitationStatus.accepted.value:
        return page("Confirmed", "Already confirmed ❤️", "Your seat next to Franco is reserved.", link_url=urls(invitation_id)["pass_url"], link_label="Download refreshed Wallet pass")
    return page("Accept invitation", "Ready to enter the Date Zone?", "Tap below to confirm the invitation. Wallet will receive a freshly generated pass the next time it is downloaded.", invitation_id, "accept")


@app.get("/decline/{invitation_id}", response_class=HTMLResponse)
def decline_page(invitation_id: str):
    invitation = require_invitation(invitation_id)
    if invitation["status"] == InvitationStatus.declined.value:
        return page("Declined", "Invitation declined 💔", "The invitation has already been marked as declined.", link_url=urls(invitation_id)["pass_url"], link_label="Download updated Wallet pass")
    return page("Decline invitation", "Decline this DatePass?", "Tap below only when you are sure. The pass status will be regenerated.", invitation_id, "decline")


@app.post("/api/respond/{invitation_id}", response_class=HTMLResponse)
def respond(invitation_id: str, action: Annotated[str, Form()]):
    if action not in {"accept", "decline"}:
        raise HTTPException(status_code=422, detail="Invalid action")
    existing = require_invitation(invitation_id)
    if existing.get("kind"):
        # only legacy invitations (no kind) respond through this route
        raise HTTPException(status_code=404, detail="Invitation not found")
    status = InvitationStatus.accepted if action == "accept" else InvitationStatus.declined
    invitation = repo.respond(invitation_id, status)
    if not invitation:
        raise HTTPException(status_code=404, detail="Invitation not found")
    pass_key = wallet.generate_and_store(invitation)
    repo.set_pass_key(invitation_id, pass_key)
    sync_google_wallet(invitation)
    publish_response_event(invitation)
    logger.info("Invitation response recorded", extra={"invitation_id": invitation_id, "status": status.value})
    if status == InvitationStatus.accepted:
        return page("Confirmed", "Confirmed ❤️", "Your seat next to Franco is officially reserved.", link_url=urls(invitation_id)["pass_url"], link_label="Download refreshed Wallet pass")
    return page("Declined", "Declined 💔", "The invitation has been marked as declined.", link_url=urls(invitation_id)["pass_url"], link_label="Download updated Wallet pass")


def status_payload(invitation: dict) -> dict:
    invitation_id = invitation["id"]
    if invitation.get("kind") == "datepass":
        link_set = datepass_urls(invitation_id, invitation["recipient_token"], invitation["creator_token"])
        return {
            "id": invitation_id,
            "kind": "datepass",
            "template_id": invitation.get("template_id", "first-date"),
            "creator_name": invitation["creator_name"],
            "recipient_name": invitation["recipient_name"],
            "date": invitation["invitation_date"],
            "place": invitation["place"],
            "message": invitation.get("message", ""),
            "status": invitation["status"],
            "plan": invitation.get("plan", "free"),
            "payment_status": invitation.get("payment_status", ""),
            "public_url": link_set["public_url"],
            "pass_url": link_set["pass_url"],
            "completed_url": link_set["completed_url"] if invitation["status"] == DatePassStatus.completed.value else "",
            "updated_at": invitation["updated_at"],
        }
    if invitation.get("kind") == "memory":
        return {
            "id": invitation_id,
            "kind": "memory",
            "partner_name": invitation["partner_name"],
            "date": invitation["memory_date"],
            "place": invitation["place"],
            "title": invitation["title"],
            "memory_number": invitation["memory_number"],
            "theme": invitation.get("theme", "midnight-romance"),
            "serial_number": invitation_id,
            "pass_url": memory_urls(invitation_id)["pass_url"],
            "preview_url": memory_urls(invitation_id)["preview_url"],
            "updated_at": invitation["updated_at"],
        }
    return {
        "id": invitation_id,
        "recipient_name": invitation["recipient_name"],
        "date": invitation["invitation_date"],
        "place": invitation["place"],
        "status": invitation["status"],
        "pass_url": urls(invitation_id)["pass_url"],
        "updated_at": invitation["updated_at"],
    }


@app.get("/status/{invitation_id}")
def get_status(invitation_id: str, request: Request):
    invitation = require_invitation(invitation_id)
    payload = status_payload(invitation)
    if "text/html" in request.headers.get("accept", ""):
        if invitation.get("kind") == "datepass":
            payload = status_payload(invitation)
            return HTMLResponse(page("DatePass status", invitation["status"].replace("_", " ").title(), f"{invitation['creator_name']} + {invitation['recipient_name']} · Place: {invitation['place']}", link_url=payload["pass_url"], link_label="Download Wallet pass"))
        if invitation.get("kind") == "memory":
            return HTMLResponse(page("Memory status", invitation["title"], f"Franco + {invitation['partner_name']} · Place: {invitation['place']}", link_url=payload["pass_url"], link_label="Download Wallet memory"))
        state = {"pending": "Waiting for confirmation ✨", "accepted": "Confirmed ❤️", "declined": "Declined 💔"}[invitation["status"]]
        return HTMLResponse(page("Invitation status", state, f"Passenger: {invitation['recipient_name']} · Destination: Date Zone · Place: {invitation['place']}", link_url=payload["pass_url"], link_label="Download Wallet pass"))
    return payload


@app.get("/api/status/{invitation_id}")
def get_status_json(invitation_id: str):
    return status_payload(require_invitation(invitation_id))


handler = Mangum(app, lifespan="off")
