import os

import pytest

os.environ.setdefault("TABLE_NAME", "test-table")
os.environ.setdefault("BUCKET_NAME", "test-bucket")
os.environ.setdefault("WALLET_SECRET_ARN", "test-secret")
os.environ.setdefault("API_BASE_URL", "https://example.com/prod")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")

from fastapi.testclient import TestClient

import app.main as main

CREATOR_KEY = "correct-key"


class FakeRepo:
    def __init__(self):
        self.items = {}

    def create(self, item):
        self.items[item["id"]] = item.copy()
        return item

    def get(self, item_id):
        item = self.items.get(item_id)
        return item.copy() if item else None

    def set_pass_key(self, item_id, pass_s3_key):
        self.items[item_id]["pass_s3_key"] = pass_s3_key

    def update_fields(self, item_id, updates):
        item = self.items.get(item_id)
        if not item:
            return None
        item.update(updates)
        return item.copy()


class FakeWallet:
    def __init__(self):
        self.last_pass_payload = None

    def generate_and_store(self, payload):
        self.last_pass_payload = payload
        return f"passes/{payload['id']}/b2b.pkpass"

    def create_download_url(self, key):
        return f"https://signed.example.com/{key}"


@pytest.fixture()
def client(monkeypatch):
    fake_repo = FakeRepo()
    fake_wallet = FakeWallet()
    monkeypatch.setattr(main, "repo", fake_repo)
    monkeypatch.setattr(main, "wallet", fake_wallet)
    monkeypatch.setattr(main, "get_wallet_secret", lambda: {"creator_api_key": CREATOR_KEY})
    test_client = TestClient(main.app)
    test_client.fake_repo = fake_repo
    test_client.fake_wallet = fake_wallet
    return test_client


def create_tenant(client, name="Studio Prueba"):
    response = client.post(
        "/api/b2b/tenants",
        json={"name": name, "vertical": "pilates"},
        headers={"X-DatePass-Creator-Key": CREATOR_KEY},
    )
    assert response.status_code == 200, response.text
    return response.json()


def tenant_headers(tenant):
    return {"X-Tenant-Id": tenant["tenant_id"], "X-Tenant-Key": tenant["api_key"]}


def create_pass(client, tenant, product_id="pilates_class_pack", fields=None):
    payload = {
        "product_id": product_id,
        "fields": fields or {"member_name": "Ana Torres", "remaining": "10", "pack_size": "10 clases"},
    }
    return client.post("/api/b2b/passes", json=payload, headers=tenant_headers(tenant))


def test_products_endpoint_is_public(client):
    response = client.get("/api/b2b/products")
    assert response.status_code == 200
    ids = {product["product_id"] for product in response.json()["products"]}
    assert "pilates_class_pack" in ids and "coupon" in ids


def test_tenant_creation_requires_creator_key(client):
    body = {"name": "Studio Prueba", "vertical": "pilates"}
    assert client.post("/api/b2b/tenants", json=body).status_code == 401
    assert client.post("/api/b2b/tenants", json=body, headers={"X-DatePass-Creator-Key": "wrong"}).status_code == 401


def test_tenant_key_is_stored_hashed(client):
    tenant = create_tenant(client)
    stored = client.fake_repo.get(tenant["tenant_id"])
    assert stored["kind"] == "tenant"
    assert tenant["api_key"] not in str(stored)
    assert len(stored["api_key_hash"]) == 64


def test_b2b_pass_creation_requires_tenant_credentials(client):
    tenant = create_tenant(client)
    payload = {"product_id": "gym_membership", "fields": {"member_name": "Ana"}}
    assert client.post("/api/b2b/passes", json=payload).status_code == 401
    bad = {"X-Tenant-Id": tenant["tenant_id"], "X-Tenant-Key": "wrong-key"}
    assert client.post("/api/b2b/passes", json=payload, headers=bad).status_code == 401


def test_create_b2b_pass_returns_urls_and_stores_item(client):
    tenant = create_tenant(client)
    response = create_pass(client, tenant)
    assert response.status_code == 200, response.text
    body = response.json()
    item = client.fake_repo.get(body["id"])
    assert item["kind"] == "b2b_pass"
    assert item["tenant_id"] == tenant["tenant_id"]
    assert item["pass_s3_key"].endswith("b2b.pkpass")
    assert body["pass_url"].endswith(f"/pass/{body['id']}")
    assert body["preview_url"].endswith(f"/b2b/passes/{body['id']}/{item['share_token']}")


def test_unknown_product_returns_422(client):
    tenant = create_tenant(client)
    response = create_pass(client, tenant, product_id="yoga_retreat", fields={"member_name": "Ana"})
    assert response.status_code == 422


def test_missing_required_field_returns_422(client):
    tenant = create_tenant(client)
    response = create_pass(client, tenant, product_id="pilates_class_pack", fields={"member_name": "Ana"})
    assert response.status_code == 422


def test_update_pass_merges_fields_and_regenerates(client):
    tenant = create_tenant(client)
    created = create_pass(client, tenant).json()
    response = client.post(
        f"/api/b2b/passes/{created['id']}/update",
        json={"fields": {"remaining": "9"}},
        headers=tenant_headers(tenant),
    )
    assert response.status_code == 200
    updated = client.fake_repo.get(created["id"])
    assert updated["fields"]["remaining"] == "9"
    assert updated["fields"]["member_name"] == "Ana Torres"
    assert client.fake_wallet.last_pass_payload["fields"]["remaining"] == "9"


def test_tenant_cannot_touch_another_tenants_pass(client):
    tenant_a = create_tenant(client, name="Studio A")
    tenant_b = create_tenant(client, name="Studio B")
    created = create_pass(client, tenant_a).json()
    response = client.post(
        f"/api/b2b/passes/{created['id']}/update",
        json={"fields": {"remaining": "0"}},
        headers=tenant_headers(tenant_b),
    )
    assert response.status_code == 404


def test_preview_escapes_html_and_shows_disclaimer(client):
    tenant = create_tenant(client, name="Studio <b>Bold</b>")
    created = create_pass(
        client,
        tenant,
        fields={"member_name": '<script>alert("x")</script>', "remaining": "5"},
    ).json()
    item = client.fake_repo.get(created["id"])
    response = client.get(f"/b2b/passes/{created['id']}/{item['share_token']}")
    assert response.status_code == 200
    body = response.text
    assert "<script>alert" not in body
    assert "&lt;script&gt;" in body
    assert "Studio &lt;b&gt;Bold&lt;/b&gt;" in body
    assert "aproximada" in body
    assert "Apple Wallet" in body


def test_preview_requires_valid_share_token(client):
    tenant = create_tenant(client)
    created = create_pass(client, tenant).json()
    assert client.get(f"/b2b/passes/{created['id']}/not-the-token").status_code == 404


def test_malformed_wallet_dates_return_422(client):
    tenant = create_tenant(client)
    payload = {
        "product_id": "coupon",
        "fields": {"offer": "2x1"},
        "expiration_date": "31/12/2026",
    }
    assert client.post("/api/b2b/passes", json=payload, headers=tenant_headers(tenant)).status_code == 422
    payload["expiration_date"] = "2026-12-31T23:59:00"  # sin zona horaria
    assert client.post("/api/b2b/passes", json=payload, headers=tenant_headers(tenant)).status_code == 422
    payload["expiration_date"] = "2026-12-31T23:59:00-06:00"
    assert client.post("/api/b2b/passes", json=payload, headers=tenant_headers(tenant)).status_code == 200


def test_non_latin1_barcode_message_returns_422(client):
    tenant = create_tenant(client)
    payload = {
        "product_id": "loyalty_card",
        "fields": {"member_name": "Ana", "balance": "10"},
        "barcode_message": "会員-0042",
    }
    assert client.post("/api/b2b/passes", json=payload, headers=tenant_headers(tenant)).status_code == 422


def test_legacy_health_still_works(client):
    response = client.get("/health")
    assert response.json() == {"ok": True, "service": "datepass"}
