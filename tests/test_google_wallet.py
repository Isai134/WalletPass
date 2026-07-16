import base64
import json
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

import app.google_wallet as google_module
from app.google_wallet import GoogleWalletService


def service() -> GoogleWalletService:
    instance = object.__new__(GoogleWalletService)
    instance.settings = SimpleNamespace(
        api_base_url="https://date.example.com",
        google_wallet_secret_arn="arn:test",
        google_wallet_issuer_id="3388000000023156382",
        google_wallet_class_id="3388000000023156382.solertia_generic_v2",
    )
    instance._access_token = ""
    instance._access_token_expires_at = 0
    return instance


def item():
    return {
        "id": "pass-123",
        "kind": "memory",
        "title": "Our First Date",
        "partner_name": "Coco",
        "memory_date": "2026-07-03T20:00:00-06:00",
        "place": "Nolitas",
        "story": "A good night.",
    }


def _decode_segment(value: str) -> dict:
    value += "=" * (-len(value) % 4)
    return json.loads(base64.urlsafe_b64decode(value))


def test_build_generic_object_uses_configured_class_and_stable_logo():
    payload = service().build_generic_object(item())
    assert payload["id"] == "3388000000023156382.pass-123"
    assert payload["classId"] == "3388000000023156382.solertia_generic_v2"
    assert payload["state"] == "ACTIVE"
    assert payload["logo"]["sourceUri"]["uri"] == "https://date.example.com/assets/google-wallet/logo.png"
    assert payload["barcode"]["type"] == "QR_CODE"


def test_save_jwt_references_existing_object(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    monkeypatch.setattr(
        google_module,
        "get_google_wallet_secret",
        lambda: {"client_email": "wallet@example.iam.gserviceaccount.com", "private_key": private_pem},
    )
    instance = service()
    monkeypatch.setattr(instance, "sync", lambda _item: "3388000000023156382.pass-123")

    save_url = instance.create_save_url(item())
    token = save_url.rsplit("/", 1)[-1]
    claims = _decode_segment(token.split(".")[1])

    assert claims["aud"] == "google"
    assert claims["typ"] == "savetowallet"
    assert claims["payload"]["genericObjects"] == [{
        "id": "3388000000023156382.pass-123",
        "classId": "3388000000023156382.solertia_generic_v2",
    }]


def test_sync_patches_an_existing_object(monkeypatch):
    instance = service()
    calls = []

    def fake_request(method, path, payload=None):
        calls.append((method, path, payload))
        return (409, {}) if method == "POST" else (200, payload)

    monkeypatch.setattr(instance, "_request", fake_request)
    assert instance.sync(item()) == "3388000000023156382.pass-123"
    assert [call[0] for call in calls] == ["POST", "PATCH"]
