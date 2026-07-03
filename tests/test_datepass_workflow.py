import base64
import os
import asyncio
from types import SimpleNamespace

from fastapi import HTTPException

os.environ.setdefault("TABLE_NAME", "test-table")
os.environ.setdefault("BUCKET_NAME", "test-bucket")
os.environ.setdefault("WALLET_SECRET_ARN", "test-secret")
os.environ.setdefault("API_BASE_URL", "https://example.com/prod")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")

import app.main as main


class FakeRepo:
    def __init__(self):
        self.items = {}

    def create(self, item):
        self.items[item["id"]] = item.copy()
        return item

    def get(self, item_id):
        return self.items.get(item_id)

    def set_pass_key(self, item_id, pass_s3_key):
        self.items[item_id]["pass_s3_key"] = pass_s3_key
        self.items[item_id]["updated_at"] = "2026-07-03T18:00:00+00:00"

    def update_fields(self, item_id, updates):
        item = self.items.get(item_id)
        if not item:
            return None
        item.update(updates)
        item["updated_at"] = "2026-07-03T18:00:00+00:00"
        return item.copy()


class FakeWallet:
    def __init__(self):
        self.last_pass_payload = None
        self.stored_photos = {}

    def generate_and_store(self, payload):
        self.last_pass_payload = payload
        suffix = "datepass-completed.pkpass" if payload.get("status") == "completed" else "datepass.pkpass"
        return f"passes/{payload['id']}/{suffix}"

    def store_datepass_photo(self, datepass_id, index, photo, extension, content_type):
        key = f"datepass-photos/{datepass_id}/{index}.{extension}"
        self.stored_photos[key] = photo
        return key

    def create_photo_url(self, key):
        return f"https://signed.example.com/{key}"

    def create_download_url(self, key):
        return f"https://signed.example.com/{key}"

    def get_object_bytes(self, key):
        return self.stored_photos[key]


class FakeUploadFile:
    def __init__(self, filename, data):
        self.filename = filename
        self._data = data

    async def read(self, size=-1):
        return self._data[:size] if size >= 0 else self._data


def install_fakes(monkeypatch):
    fake_repo = FakeRepo()
    fake_wallet = FakeWallet()
    monkeypatch.setattr(main, "repo", fake_repo)
    monkeypatch.setattr(main, "wallet", fake_wallet)
    return fake_repo, fake_wallet


def png_bytes():
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
    )


def create_payload(plan="free"):
    return {
        "template_id": "first-date",
        "creator_name": "Franco",
        "creator_contact": "franco@example.com",
        "recipient_name": "Coco",
        "date": "2026-07-03T20:00",
        "place": "Nolitas",
        "message": "Vamos por cafe y algo rico.",
        "plan": plan,
    }


def test_create_mobile_form_loads():
    body = main.create_datepass_form()
    assert "Crear DatePass" in body
    assert 'name="template_id"' in body
    assert 'name="plan"' in body


def test_create_datepass_free_returns_public_and_manage_links(monkeypatch):
    repo, wallet = install_fakes(monkeypatch)

    payload = main.create_datepass(**create_payload())

    item = repo.get(payload["id"])
    assert item["kind"] == "datepass"
    assert item["status"] == "pending_response"
    assert item["plan"] == "free"
    assert payload["public_url"].endswith(f"/d/{payload['id']}/{item['recipient_token']}")
    assert payload["manage_url"].endswith(f"/manage/{payload['id']}/{item['creator_token']}")
    assert wallet.last_pass_payload["template_id"] == "first-date"


def test_paid_datepass_waits_for_demo_payment(monkeypatch):
    repo, _ = install_fakes(monkeypatch)

    created = main.create_datepass(**create_payload("paid"))
    item = repo.get(created["id"])
    try:
        main.respond_datepass(created["id"], action="accept", recipient_token=item["recipient_token"])
    except HTTPException as exc:
        blocked_status = exc.status_code
    else:
        raise AssertionError("Expected payment block")
    paid = main.mark_demo_payment(created["id"], creator_token=item["creator_token"])

    assert blocked_status == 409
    assert paid.status_code == 303
    assert repo.get(created["id"])["payment_status"] == "paid_demo"
    assert repo.get(created["id"])["status"] == "pending_response"


def test_recipient_can_propose_change(monkeypatch):
    repo, _ = install_fakes(monkeypatch)

    created = main.create_datepass(**create_payload())
    item = repo.get(created["id"])
    response = main.respond_datepass(
        created["id"],
        action="propose",
        recipient_token=item["recipient_token"],
        proposed_date="2026-07-04T19:00",
        proposed_place="Cafe nuevo",
        note="Mejor un dia despues.",
    )

    updated = repo.get(created["id"])
    assert response.status_code == 303
    assert updated["status"] == "change_requested"
    assert updated["change_request"]["proposed_place"] == "Cafe nuevo"
    assert updated["change_request"]["proposed_date"] == "2026-07-04T19:00:00-06:00"


def test_completed_accepts_up_to_three_photos_and_builds_share_image(monkeypatch):
    repo, wallet = install_fakes(monkeypatch)

    created = main.create_datepass(**create_payload())
    item = repo.get(created["id"])
    main.respond_datepass(created["id"], action="accept", recipient_token=item["recipient_token"])

    response = asyncio.run(
        main.complete_datepass(
            created["id"],
            request=SimpleNamespace(headers={}),
            recipient_token=item["recipient_token"],
            title="DatePass Completed",
            message="Una cita muy bonita.",
            photo1=FakeUploadFile("one.png", png_bytes()),
            photo2=FakeUploadFile("two.png", png_bytes()),
            photo3=FakeUploadFile("three.png", png_bytes()),
        )
    )
    share = main.completed_share_image(created["id"], item["recipient_token"])

    updated = repo.get(created["id"])
    assert response["status"] == "completed"
    assert updated["status"] == "completed"
    assert len(updated["photo_s3_keys"]) == 3
    assert "strip.png" in wallet.last_pass_payload["photo_assets"]
    assert share.media_type == "image/png"
