import io
import os
from types import SimpleNamespace

import pytest
from PIL import Image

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
from app.b2b_catalog import get_product
from app.b2b_pass import build_b2b_pass_json
from app.branding.adapters.apple_wallet import bundle_asset_files
from app.branding.assets import normalize_brand_asset
from app.branding.tenant_theme import new_brand_theme_item, resolve_tenant_brand_theme
from app.wallet_pass import WalletPassService


class FakeRepo:
    def __init__(self):
        self.items = {}

    def create(self, item):
        if item["id"] in self.items:
            raise ValueError("duplicate")
        self.items[item["id"]] = item.copy()
        return item

    def get(self, item_id):
        item = self.items.get(item_id)
        return item.copy() if item else None

    def delete(self, item_id):
        self.items.pop(item_id, None)

    def update_fields(self, item_id, updates):
        item = self.items.get(item_id)
        if not item:
            return None
        item.update(updates)
        return item.copy()

    def set_pass_key(self, item_id, pass_s3_key):
        self.items[item_id]["pass_s3_key"] = pass_s3_key

    def list_by_tenant(self, tenant_id, kind="b2b_pass"):
        return [
            item.copy()
            for item in self.items.values()
            if item.get("tenant_id") == tenant_id and item.get("kind") == kind
        ]


class FakeWallet:
    def __init__(self):
        self.objects = {}
        self.last_pass_payload = None
        self.asset_counter = 0

    def generate_and_store(self, payload):
        self.last_pass_payload = payload.copy()
        return f"passes/{payload['id']}/b2b.pkpass"

    def create_download_url(self, key):
        return f"https://signed.example.com/{key}"

    def store_brand_assets(self, tenant_id, scope, assets):
        self.asset_counter += 1
        refs = {}
        for filename, payload in assets.items():
            key = f"brand-assets/{tenant_id}/{scope}/set-{self.asset_counter}/{filename}"
            refs[filename] = key
            self.objects[key] = payload
        return refs

    def get_object_bytes(self, key):
        return self.objects[key]


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SESSION_SECRET", "branding-session-secret")
    repo = FakeRepo()
    wallet = FakeWallet()
    monkeypatch.setattr(main, "repo", repo)
    monkeypatch.setattr(main, "wallet", wallet)
    monkeypatch.setattr(main, "get_wallet_secret", lambda: {"creator_api_key": "creator-key"})
    test_client = TestClient(main.app)
    test_client.fake_repo = repo
    test_client.fake_wallet = wallet
    return test_client


def signup(client):
    response = client.post(
        "/api/auth/signup",
        json={
            "owner_name": "Ana Torres",
            "business_name": "Studio Norte",
            "email": "ana@studionorte.mx",
            "password": "super-secreta-1",
            "vertical": "gym",
            "brand_color": "#101820",
            "logo_url": "https://legacy.example/logo.png",
        },
    )
    assert response.status_code == 200, response.text
    return next(item for item in client.fake_repo.items.values() if item.get("kind") == "tenant")


def png(width, height, color=(30, 80, 160, 255)):
    output = io.BytesIO()
    Image.new("RGBA", (width, height), color).save(output, "PNG")
    return output.getvalue()


def test_lazy_migration_canonicalizes_legacy_color_without_fetching_logo():
    tenant = {
        "id": "tenant-1",
        "name": "Studio Norte",
        "vertical": "gym",
        "brand_color": "#101820",
        "logo_url": "https://legacy.example/logo.png",
    }
    item = new_brand_theme_item(tenant, "2026-07-13T00:00:00+00:00")
    assert item["id"] == "brand-theme#tenant-1"
    assert item["preset_id"] == "gym"
    assert item["colors"] == {
        "background": "rgb(16, 24, 32)",
        "foreground": "rgb(255, 255, 255)",
        "label": "rgb(255, 255, 255)",
    }
    assert item["assets"] == {}
    assert item["legacy_logo_url"].startswith("https://")


def test_resolution_order_is_pass_product_tenant_preset():
    tenant = {"id": "tenant-1", "name": "Studio Norte", "vertical": "gym"}
    product = get_product("gym_membership")
    theme = {
        "version": 4,
        "preset_id": "gym",
        "logo_text": "General",
        "colors": {"background": "rgb(0, 0, 0)"},
        "assets": {"logo.png": "brand-assets/tenant-1/tenant/a/logo.png"},
        "product_overrides": {
            "gym_membership": {
                "logo_text": "Membresías",
                "colors": {"label": "rgb(180, 180, 180)"},
                "assets": {"logo.png": "brand-assets/tenant-1/product/b/logo.png"},
            }
        },
    }
    resolved = resolve_tenant_brand_theme(
        tenant,
        product,
        theme,
        {"logo_text": "VIP", "colors": {"foreground": "rgb(250, 250, 250)"}},
    )
    assert resolved.logo_text == "VIP"
    assert resolved.colors.background == "rgb(0, 0, 0)"
    assert resolved.colors.foreground == "rgb(250, 250, 250)"
    assert resolved.colors.label == "rgb(180, 180, 180)"
    assert resolved.asset_refs["logo.png"].endswith("product/b/logo.png")
    assert resolved.sources == {"preset": "tenant", "colors": "pass", "logo_text": "pass", "assets": "product"}


def test_corrupt_persisted_colors_fall_back_but_strict_updates_fail():
    tenant = {"id": "tenant-1", "name": "Studio Norte", "vertical": "gym"}
    product = get_product("gym_membership")
    item = {
        "version": 2,
        "preset_id": "gym",
        "colors": {"background": "rgb(255, 255, 255)", "foreground": "rgb(255, 255, 255)"},
    }
    safe = resolve_tenant_brand_theme(tenant, product, item)
    assert safe.colors.background == "rgb(13, 17, 23)"
    with pytest.raises(ValueError, match="contrast"):
        resolve_tenant_brand_theme(tenant, product, item, strict_config=True)


@pytest.mark.parametrize(
    "kind,source_size,expected",
    [
        ("icon", (128, 128), {"icon.png": (29, 29), "icon@2x.png": (58, 58), "icon@3x.png": (87, 87)}),
        ("logo", (600, 200), {"logo.png": (160, 50), "logo@2x.png": (320, 100), "logo@3x.png": (480, 150)}),
        (
            "strip",
            (1000, 400),
            {
                "strip-store.png": (375, 144),
                "strip-store@2x.png": (750, 288),
                "strip-store@3x.png": (1125, 432),
                "strip-event.png": (375, 98),
                "strip-event@2x.png": (750, 196),
                "strip-event@3x.png": (1125, 294),
            },
        ),
        ("thumbnail", (300, 300), {"thumbnail.png": (90, 90), "thumbnail@2x.png": (180, 180), "thumbnail@3x.png": (270, 270)}),
    ],
)
def test_asset_pipeline_generates_exact_wallet_variants(kind, source_size, expected):
    assets = normalize_brand_asset(kind, png(*source_size), f"{kind}.png")
    assert set(assets) == set(expected)
    for filename, size in expected.items():
        with Image.open(io.BytesIO(assets[filename])) as image:
            assert image.size == size
            assert image.format == "PNG"


def test_asset_pipeline_rejects_small_and_non_image_uploads():
    with pytest.raises(ValueError, match="Resolución insuficiente"):
        normalize_brand_asset("icon", png(20, 20), "tiny.png")
    with pytest.raises(ValueError, match="no es una imagen válida"):
        normalize_brand_asset("logo", b"not-an-image", "logo.svg")
    with pytest.raises(ValueError, match="horizontal"):
        normalize_brand_asset("strip", png(800, 800), "square.png")


def test_branding_dashboard_is_authenticated_and_never_exposes_asset_keys(client):
    assert client.get("/branding", follow_redirects=False).status_code == 303
    signup(client)
    response = client.get("/api/my/branding")
    assert response.status_code == 200
    body = response.json()
    assert body["theme"]["preset_id"] == "gym"
    assert body["theme"]["colors"]["background"] == "rgb(16, 24, 32)"
    assert {preset["theme_id"] for preset in body["presets"]} >= {"base", "gym", "pilates", "wellness", "events", "loyalty"}
    page = client.get("/branding")
    assert "Preview en vivo" in page.text and "Identidad de marca" in page.text
    assert "brand-assets/" not in page.text


def test_theme_update_product_override_and_pass_snapshot(client):
    tenant = signup(client)
    current = client.get("/api/my/branding").json()["theme"]
    updated = client.put(
        "/api/my/branding",
        json={
            "version": current["version"],
            "preset_id": "gym",
            "logo_text": "Studio Norte",
            "colors": {
                "background": "#101820",
                "foreground": "#ffffff",
                "label": "#ffb347",
            },
            "product_overrides": {
                "coupon": {
                    "preset_id": "loyalty",
                    "logo_text": "Norte Rewards",
                    "colors": {
                        "background": "#7a1025",
                        "foreground": "#ffffff",
                        "label": "#ffd6a5",
                    },
                }
            },
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["theme"]["version"] == current["version"] + 1

    created = client.post(
        "/api/my/passes",
        json={"product_id": "coupon", "fields": {"offer": "2x1 en smoothies"}},
    )
    assert created.status_code == 200, created.text
    item = client.fake_repo.get(created.json()["id"])
    snapshot = item["brand_snapshot"]
    assert item["tenant_id"] == tenant["id"]
    assert snapshot["preset_id"] == "loyalty"
    assert snapshot["logo_text"] == "Norte Rewards"
    assert snapshot["colors"]["background"] == "rgb(122, 16, 37)"
    assert snapshot["tenant_theme_version"] == updated.json()["theme"]["version"]

    # A later tenant edit does not mutate the already-issued pass snapshot.
    latest = updated.json()["theme"]
    changed = client.put(
        "/api/my/branding",
        json={
            "version": latest["version"],
            "preset_id": "wellness",
            "logo_text": "Nueva Marca",
            "colors": {},
            "product_overrides": {},
        },
    )
    assert changed.status_code == 200
    assert client.fake_repo.get(item["id"])["brand_snapshot"] == snapshot


def test_per_pass_branding_override_wins_and_is_validated(client):
    signup(client)
    client.get("/api/my/branding")
    response = client.post(
        "/api/my/passes",
        json={
            "product_id": "gym_membership",
            "fields": {"member_name": "Luis"},
            "branding": {
                "preset_id": "events",
                "logo_text": "VIP Night",
                "colors": {"background": "#111111", "foreground": "#ffffff", "label": "#d4af77"},
            },
        },
    )
    assert response.status_code == 200, response.text
    snapshot = client.fake_repo.get(response.json()["id"])["brand_snapshot"]
    assert snapshot["preset_id"] == "events"
    assert snapshot["logo_text"] == "VIP Night"
    assert snapshot["sources"]["colors"] == "pass"

    bad = client.post(
        "/api/my/passes",
        json={
            "product_id": "gym_membership",
            "fields": {"member_name": "Luis"},
            "branding": {"colors": {"background": "#ffffff", "foreground": "#ffffff", "label": "#ffffff"}},
        },
    )
    assert bad.status_code == 422 and "contrast" in bad.text


def test_theme_api_rejects_unknown_unsafe_and_stale_updates(client):
    signup(client)
    current = client.get("/api/my/branding").json()["theme"]
    base = {"version": current["version"], "logo_text": None, "colors": {}, "product_overrides": {}}
    assert client.put("/api/my/branding", json={**base, "preset_id": "missing"}).status_code == 422
    unsafe = client.put(
        "/api/my/branding",
        json={
            **base,
            "preset_id": "gym",
            "colors": {"background": "#ffffff", "foreground": "#ffffff", "label": "#ffffff"},
        },
    )
    assert unsafe.status_code == 422 and "contrast" in unsafe.text
    good = client.put("/api/my/branding", json={**base, "preset_id": "gym"})
    assert good.status_code == 200
    stale = client.put("/api/my/branding", json={**base, "preset_id": "gym"})
    assert stale.status_code == 409


def test_asset_upload_preview_and_inherit_flow(client):
    signup(client)
    current = client.get("/api/my/branding").json()["theme"]
    uploaded = client.post(
        "/api/my/branding/assets/strip",
        data={"expected_version": str(current["version"]), "product_id": "gym_membership"},
        files={"file": ("hero.png", png(1000, 400), "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    theme = uploaded.json()["theme"]
    assert theme["product_overrides"]["gym_membership"]["assets"]["strip"] is True
    assert "brand-assets/" not in uploaded.text

    image = client.get(
        "/api/my/branding/assets/strip-store@2x.png",
        params={"product_id": "gym_membership"},
    )
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(image.content)) as rendered:
        assert rendered.size == (750, 288)

    removed = client.delete(
        "/api/my/branding/assets/strip",
        params={"expected_version": theme["version"], "product_id": "gym_membership"},
    )
    assert removed.status_code == 200
    assert removed.json()["theme"]["product_overrides"]["gym_membership"]["assets"]["strip"] is False
    # Immutable objects remain available for snapshots even after inheriting.
    assert client.fake_wallet.objects


def test_bad_asset_upload_does_not_advance_theme_version(client):
    signup(client)
    current = client.get("/api/my/branding").json()["theme"]
    response = client.post(
        "/api/my/branding/assets/icon",
        data={"expected_version": str(current["version"]), "product_id": ""},
        files={"file": ("tiny.png", png(20, 20), "image/png")},
    )
    assert response.status_code == 422
    assert client.get("/api/my/branding").json()["theme"]["version"] == current["version"]


def test_builder_prefers_snapshot_and_can_suppress_logo_text():
    item = {
        "id": "pass-1",
        "kind": "b2b_pass",
        "tenant_name": "Old Name",
        "product_id": "gym_membership",
        "fields": {"member_name": "Ana"},
        "brand_snapshot": {
            "logo_text": "",
            "colors": {
                "background": "rgb(1, 2, 3)",
                "foreground": "rgb(255, 255, 255)",
                "label": "rgb(200, 200, 200)",
            },
        },
    }
    pass_json = build_b2b_pass_json(
        item,
        pass_type_identifier="pass.com.test",
        team_identifier="TEAM123",
        organization_name="DatePASS",
        api_base_url="https://example.com",
    )
    assert pass_json["backgroundColor"] == "rgb(1, 2, 3)"
    assert "logoText" not in pass_json


def test_wallet_adapter_overlays_custom_assets_and_thumbnail():
    from app.branding import get_theme

    custom = {
        "logo.png": b"tenant-logo",
        "thumbnail.png": b"tenant-thumb",
        "thumbnail@2x.png": b"tenant-thumb-2x",
    }
    files = bundle_asset_files(get_theme("events"), pass_style="generic", custom_assets=custom)
    assert files["logo.png"] == b"tenant-logo"
    assert files["thumbnail.png"] == b"tenant-thumb"
    event = bundle_asset_files(get_theme("events"), pass_style="eventTicket", custom_assets=custom)
    assert "strip.png" in event
    assert "thumbnail.png" not in event


def test_wallet_service_filters_cross_tenant_asset_refs(monkeypatch):
    service = object.__new__(WalletPassService)
    service.settings = SimpleNamespace(api_base_url="https://example.com")
    requested = []
    monkeypatch.setattr(service, "get_object_bytes", lambda key: requested.append(key) or b"asset")
    assets = service._custom_brand_assets(
        {
            "tenant_id": "tenant-a",
            "brand_snapshot": {
                "assets": {
                    "logo.png": "brand-assets/tenant-a/tenant/set/logo.png",
                    "icon.png": "brand-assets/tenant-b/tenant/set/icon.png",
                    "not-allowed.png": "brand-assets/tenant-a/tenant/set/not-allowed.png",
                }
            },
        }
    )
    assert assets == {"logo.png": b"asset"}
    assert requested == ["brand-assets/tenant-a/tenant/set/logo.png"]
