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
        if item["id"] in self.items:
            raise ValueError("Duplicate id")
        self.items[item["id"]] = item.copy()
        return item

    def get(self, item_id):
        item = self.items.get(item_id)
        return item.copy() if item else None

    def delete(self, item_id):
        self.items.pop(item_id, None)

    def list_by_tenant(self, tenant_id, kind="b2b_pass"):
        return [
            item.copy()
            for item in self.items.values()
            if item.get("tenant_id") == tenant_id and item.get("kind") == kind
        ]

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
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    fake_repo = FakeRepo()
    monkeypatch.setattr(main, "repo", fake_repo)
    monkeypatch.setattr(main, "wallet", FakeWallet())
    monkeypatch.setattr(main, "get_wallet_secret", lambda: {"creator_api_key": CREATOR_KEY})
    test_client = TestClient(main.app)
    test_client.fake_repo = fake_repo
    return test_client


SIGNUP = {
    "owner_name": "Ana Torres",
    "business_name": "Café Central",
    "email": "ana@cafecentral.mx",
    "password": "super-secreta-1",
    "vertical": "loyalty",
    "phone": "+52 81 0000 0000",
    "website": "https://cafecentral.mx",
}


def signup(client, **overrides):
    response = client.post("/api/auth/signup", json={**SIGNUP, **overrides})
    assert response.status_code == 200, response.text
    return response.json()


def test_signup_and_login_pages_render(client):
    for path, marker in (("/signup", "Crea tu cuenta"), ("/login", "Bienvenido")):
        response = client.get(path)
        assert response.status_code == 200
        assert marker in response.text
        assert "--shadow-soft" in response.text  # Soft UI tokens present


def test_signup_creates_user_tenant_and_hashed_password(client):
    body = signup(client)
    assert body["business"]["name"] == "Café Central"
    items = client.fake_repo.items.values()
    user = next(item for item in items if item.get("kind") == "user")
    tenant = next(item for item in items if item.get("kind") == "tenant")
    pointer = client.fake_repo.get("user-email#ana@cafecentral.mx")
    assert pointer["user_id"] == user["id"]
    assert user["tenant_id"] == tenant["id"]
    assert tenant["owner_user_id"] == user["id"]
    assert tenant["plan"] == "starter" and tenant["status"] == "active"
    assert user["password_hash"].startswith("pbkdf2_sha256$")
    assert SIGNUP["password"] not in str(client.fake_repo.items)
    # tenant credentials never reach the browser
    assert "api_key" not in body.get("business", {})
    assert "tenant_id" not in str(body)


def test_signup_rejects_duplicate_email(client):
    signup(client)
    response = client.post("/api/auth/signup", json=SIGNUP)
    assert response.status_code == 409


def test_login_logout_cycle(client):
    signup(client)
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401

    bad = client.post("/api/auth/login", json={"email": SIGNUP["email"], "password": "incorrecta-123"})
    assert bad.status_code == 401
    good = client.post("/api/auth/login", json={"email": SIGNUP["email"], "password": SIGNUP["password"]})
    assert good.status_code == 200
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == SIGNUP["email"]

    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    # server-side session item was removed, not just the cookie
    assert not [item for item in client.fake_repo.items.values() if item.get("kind") == "session"]


def test_unauthenticated_pages_redirect_to_login(client):
    for path in ("/dashboard", "/passes", "/settings"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303, path
        assert response.headers["location"] == "/login"


def test_dashboard_shows_real_stats(client):
    signup(client)
    created = client.post(
        "/api/my/passes",
        json={"product_id": "loyalty_card", "fields": {"member_name": "Diego", "balance": "100"}},
    )
    assert created.status_code == 200, created.text
    page = client.get("/dashboard")
    assert page.status_code == 200
    assert "Café Central" in page.text
    assert "Tarjeta de Lealtad" in page.text
    data = client.get("/api/dashboard").json()
    assert data["stats"] == {"total": 1, "active": 1}


def test_authenticated_create_page_has_no_credential_inputs(client):
    signup(client)
    page = client.get("/create").text
    assert "/api/my/passes" in page
    assert 'id="tenant-id"' not in page and 'id="tenant-key"' not in page
    assert 'value="datepass_legacy"' in page  # legacy DatePass still creatable
    assert "Mis pases" in page  # SaaS nav shell


def test_public_create_page_keeps_datepass_and_integration_mode(client):
    page = client.get("/create").text
    assert 'name="template_id"' in page and "Crear DatePass" in page
    assert "/api/b2b/passes" in page and "X-Tenant-Id" in page  # hidden integration mode
    assert "Crear cuenta de negocio" in page  # login CTA for business tiles


def test_my_passes_are_tenant_scoped(client):
    signup(client)
    mine = client.post(
        "/api/my/passes",
        json={"product_id": "coupon", "fields": {"offer": "2x1 en bebidas"}},
    ).json()
    client.post("/api/auth/logout")

    signup(client, email="otro@negocio.mx", business_name="Otro Negocio")
    other = client.post(
        "/api/my/passes",
        json={"product_id": "gym_membership", "fields": {"member_name": "Luis"}},
    ).json()

    listed = client.get("/api/my/passes").json()["passes"]
    assert [item["id"] for item in listed] == [other["id"]]
    # detail + download guard against cross-tenant access
    assert client.get(f"/api/my/passes/{mine['id']}").status_code == 404
    assert client.get(f"/api/my/passes/{mine['id']}/download", follow_redirects=False).status_code == 404
    assert client.get(f"/passes/{mine['id']}", follow_redirects=False).status_code == 404
    good = client.get(f"/api/my/passes/{other['id']}/download", follow_redirects=False)
    assert good.status_code == 302
    assert good.headers["location"].startswith("https://signed.example.com/")


def test_pass_detail_and_public_share_flow(client):
    signup(client)
    created = client.post(
        "/api/my/passes",
        json={"product_id": "pilates_membership", "fields": {"member_name": "Valeria"}},
    ).json()
    detail = client.get(f"/passes/{created['id']}")
    assert detail.status_code == 200
    assert "Valeria" in detail.text and "Apple Wallet" in detail.text
    # public share routes still work without a session
    client.post("/api/auth/logout")
    preview_path = created["preview_url"].removeprefix("https://example.com/prod")
    assert client.get(preview_path).status_code == 200


def test_settings_page_and_business_update(client):
    signup(client)
    assert client.get("/settings").status_code == 200
    updated = client.patch(
        "/api/my/business",
        json={"name": "Café Central MX", "phone": "+52 81 1111 1111", "brand_color": "#4c5fe4"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Café Central MX"
    tenant = next(item for item in client.fake_repo.items.values() if item.get("kind") == "tenant")
    assert tenant["brand_color"] == "#4c5fe4"


def test_signup_gates_outside_development(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SIGNUP_INVITE_CODE", raising=False)
    assert client.post("/api/auth/signup", json=SIGNUP).status_code == 503

    monkeypatch.setenv("SIGNUP_INVITE_CODE", "beta-2026")
    assert client.post("/api/auth/signup", json={**SIGNUP, "invite_code": "nope"}).status_code == 403
    assert client.post("/api/auth/signup", json={**SIGNUP, "invite_code": "beta-2026"}).status_code == 200


def test_rotate_key_invalidates_old_tenant_key(client):
    tenant = client.post(
        "/api/b2b/tenants",
        json={"name": "Studio API", "vertical": "pilates"},
        headers={"X-DatePass-Creator-Key": CREATOR_KEY},
    ).json()
    old_headers = {"X-Tenant-Id": tenant["tenant_id"], "X-Tenant-Key": tenant["api_key"]}
    payload = {"product_id": "coupon", "fields": {"offer": "2x1"}}
    assert client.post("/api/b2b/passes", json=payload, headers=old_headers).status_code == 200

    assert client.post(f"/api/b2b/tenants/{tenant['tenant_id']}/rotate-key").status_code == 401
    rotated = client.post(
        f"/api/b2b/tenants/{tenant['tenant_id']}/rotate-key",
        headers={"X-DatePass-Creator-Key": CREATOR_KEY},
    )
    assert rotated.status_code == 200
    new_key = rotated.json()["api_key"]
    assert new_key != tenant["api_key"]
    assert client.post("/api/b2b/passes", json=payload, headers=old_headers).status_code == 401
    new_headers = {"X-Tenant-Id": tenant["tenant_id"], "X-Tenant-Key": new_key}
    assert client.post("/api/b2b/passes", json=payload, headers=new_headers).status_code == 200


def test_no_secret_material_in_rendered_pages(client):
    signup(client)
    for path in ("/create", "/dashboard", "/passes", "/settings", "/signup", "/login"):
        page = client.get(path, follow_redirects=True).text
        assert "creator_api_key" not in page, path
        assert "api_key_hash" not in page, path
        assert "password_hash" not in page, path


def test_soft_ui_tokens_and_responsiveness(client):
    signup(client)
    for path in ("/dashboard", "/passes", "/settings", "/create"):
        page = client.get(path).text
        for token in ("--surface-raised", "--shadow-soft", "--shadow-inset", "--radius-xl", "--transition"):
            assert token in page, (path, token)
        assert "@media (max-width" in page, path
        assert 'name="viewport"' in page, path
