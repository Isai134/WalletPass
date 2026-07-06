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
from app.b2b_catalog import PRODUCTS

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
    def generate_and_store(self, payload):
        return f"passes/{payload['id']}/b2b.pkpass"

    def create_download_url(self, key):
        return f"https://signed.example.com/{key}"


@pytest.fixture()
def client(monkeypatch):
    fake_repo = FakeRepo()
    monkeypatch.setattr(main, "repo", fake_repo)
    monkeypatch.setattr(main, "wallet", FakeWallet())
    monkeypatch.setattr(main, "get_wallet_secret", lambda: {"creator_api_key": CREATOR_KEY})
    test_client = TestClient(main.app)
    test_client.fake_repo = fake_repo
    return test_client


def test_create_page_lists_every_card_type(client):
    response = client.get("/create")
    assert response.status_code == 200
    page = response.text
    # legacy romantic flow stays selectable and functional
    assert 'value="datepass_legacy"' in page
    assert 'name="template_id"' in page
    assert 'name="plan"' in page
    assert "Crear DatePass" in page
    for product in PRODUCTS:
        assert f'value="{product.product_id}"' in page, product.product_id
        assert product.display_name in page


def test_create_page_wires_real_endpoints_not_demo(client):
    page = client.get("/create").text
    assert "/api/b2b/passes" in page
    assert "/api/datepasses" in page
    assert "X-Tenant-Id" in page and "X-Tenant-Key" in page
    # demo fixtures may appear only as placeholders, never as submitted ids
    assert "demo-pilates" not in page


def test_products_endpoint_exposes_form_schema(client):
    response = client.get("/api/b2b/products")
    assert response.status_code == 200
    products = {product["product_id"]: product for product in response.json()["products"]}
    coupon = products["coupon"]
    assert coupon["supports_barcode"] is True
    assert coupon["supports_expiration"] is True
    assert coupon["default_terms"]
    offer = next(field for field in coupon["fields"] if field["key"] == "offer")
    assert offer["required"] is True
    assert offer["location"] == "primary"
    assert offer["max_length"] == 40
    for product in products.values():
        assert product["fields"], product["product_id"]


def _tenant(client):
    response = client.post(
        "/api/b2b/tenants",
        json={"name": "Studio Prueba", "vertical": "pilates"},
        headers={"X-DatePass-Creator-Key": CREATOR_KEY},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_ui_flow_creates_pass_preview_and_download(client):
    """Mirrors what the /create page does for a business card type."""
    tenant = _tenant(client)
    headers = {"X-Tenant-Id": tenant["tenant_id"], "X-Tenant-Key": tenant["api_key"]}
    created = client.post(
        "/api/b2b/passes",
        json={
            "product_id": "loyalty_card",
            "fields": {"member_name": "Ana Torres", "balance": "1,250", "tier": "Oro"},
            "terms": "Puntos sin valor en efectivo.",
        },
        headers=headers,
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["id"] and body["serial_number"] == body["id"]

    preview = client.get(body["preview_url"].removeprefix("https://example.com/prod"))
    assert preview.status_code == 200
    assert "Ana Torres" in preview.text

    download = client.get(
        body["pass_url"].removeprefix("https://example.com/prod"),
        follow_redirects=False,
    )
    assert download.status_code == 302
    assert download.headers["location"].startswith("https://signed.example.com/")
