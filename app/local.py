from __future__ import annotations

import os
from urllib.parse import quote, unquote

os.environ.setdefault("TABLE_NAME", "local-datepass")
os.environ.setdefault("BUCKET_NAME", "local-datepass")
os.environ.setdefault("WALLET_SECRET_ARN", "local-datepass")
os.environ.setdefault("API_BASE_URL", "http://127.0.0.1:8100")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "local")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "local")
os.environ.setdefault("APP_ENV", "development")

from fastapi import HTTPException
from fastapi.responses import Response

from . import main
from .models import utc_now_iso


class LocalRepository:
    def __init__(self) -> None:
        self.items: dict[str, dict] = {}

    def create(self, item: dict) -> dict:
        if item["id"] in self.items:
            raise ValueError("Duplicate id")
        self.items[item["id"]] = item.copy()
        return item

    def get(self, item_id: str) -> dict | None:
        item = self.items.get(item_id)
        return item.copy() if item else None

    def set_pass_key(self, item_id: str, pass_s3_key: str) -> None:
        item = self.items[item_id]
        item["pass_s3_key"] = pass_s3_key
        item["updated_at"] = utc_now_iso()

    def delete(self, item_id: str) -> None:
        self.items.pop(item_id, None)

    def list_by_tenant(self, tenant_id: str, kind: str = "b2b_pass") -> list[dict]:
        return [
            item.copy()
            for item in self.items.values()
            if item.get("tenant_id") == tenant_id and item.get("kind") == kind
        ]

    def update_fields(self, item_id: str, updates: dict) -> dict | None:
        item = self.items.get(item_id)
        if not item:
            return None
        item.update(updates)
        item["updated_at"] = utc_now_iso()
        return item.copy()

    def respond(self, invitation_id, status):
        item = self.items.get(invitation_id)
        if not item:
            return None
        now = utc_now_iso()
        item["status"] = status.value
        item["updated_at"] = now
        if status.value == "accepted":
            item["accepted_at"] = now
        else:
            item["declined_at"] = now
        return item.copy()


class LocalWallet:
    def __init__(self) -> None:
        self.photos: dict[str, bytes] = {}

    def generate_and_store(self, payload: dict) -> str:
        filename = "datepass-completed.pkpass" if payload.get("status") == "completed" else "datepass.pkpass"
        return f"local-passes/{payload['id']}/{filename}"

    def store_memory_photo(self, memory_id: str, photo: bytes, extension: str, content_type: str) -> str:
        key = f"local-memory-photos/{memory_id}/photo.{extension}"
        self.photos[key] = photo
        return key

    def store_datepass_photo(self, datepass_id: str, index: int, photo: bytes, extension: str, content_type: str) -> str:
        key = f"local-datepass-photos/{datepass_id}/{index}.{extension}"
        self.photos[key] = photo
        return key

    def create_download_url(self, pass_s3_key: str) -> str:
        return f"{main.settings.api_base_url}/local/download/{quote(pass_s3_key, safe='')}"

    def create_photo_url(self, photo_s3_key: str) -> str:
        return f"{main.settings.api_base_url}/local/photo/{quote(photo_s3_key, safe='')}"

    def get_object_bytes(self, key: str) -> bytes:
        return self.photos[key]


main.repo = LocalRepository()
main.wallet = LocalWallet()
app = main.app


@app.get("/local/download/{encoded_key:path}")
def local_download(encoded_key: str):
    key = unquote(encoded_key)
    filename = key.rsplit("/", 1)[-1] or "datepass.pkpass"
    return Response(
        content=b"Local DatePass placeholder. Deploy to AWS for a signed Apple Wallet pass.",
        media_type="application/vnd.apple.pkpass",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/local/photo/{encoded_key:path}")
def local_photo(encoded_key: str):
    key = unquote(encoded_key)
    try:
        data = main.wallet.get_object_bytes(key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Photo not found") from exc
    content_type = "image/png" if key.endswith(".png") else "image/jpeg"
    return Response(content=data, media_type=content_type)
