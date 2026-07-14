import json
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

from PIL import Image

from app.branding import engine
from app.branding.adapters.apple_wallet import bundle_asset_files, wallet_colors
from app.branding.validation import ThemeValidationError
from app.b2b_catalog import get_product
from app.b2b_pass import build_b2b_pass_json
from app.b2b_themes import get_theme as get_preview_theme

BUILTIN_THEMES = {"base", "romantic", "pilates", "gym", "wellness", "events", "loyalty"}

# Parity lock: the exact Wallet colors every product shipped with before the
# theme engine existed. If a theme.json edit changes any of these, this test
# must fail so the change is a conscious decision, not an accident.
ORIGINAL_PRODUCT_COLORS = {
    "datepass_invitation": ("rgb(24, 27, 35)", "rgb(255, 255, 255)", "rgb(255, 202, 190)"),
    "datepass_completed": ("rgb(48, 31, 76)", "rgb(255, 255, 255)", "rgb(230, 202, 255)"),
    "pilates_membership": ("rgb(242, 236, 228)", "rgb(59, 50, 43)", "rgb(122, 90, 60)"),
    "pilates_class_pack": ("rgb(242, 236, 228)", "rgb(59, 50, 43)", "rgb(122, 90, 60)"),
    "gym_membership": ("rgb(13, 17, 23)", "rgb(255, 255, 255)", "rgb(255, 92, 53)"),
    "gym_day_pass": ("rgb(13, 17, 23)", "rgb(255, 255, 255)", "rgb(255, 92, 53)"),
    "wellness_package": ("rgb(250, 246, 243)", "rgb(74, 60, 62)", "rgb(142, 96, 80)"),
    "event_ticket": ("rgb(10, 14, 26)", "rgb(255, 255, 255)", "rgb(212, 175, 119)"),
    "coupon": ("rgb(200, 16, 46)", "rgb(255, 255, 255)", "rgb(255, 214, 165)"),
    "loyalty_card": ("rgb(22, 33, 46)", "rgb(255, 255, 255)", "rgb(214, 178, 106)"),
}

VALID_THEME_DOC = {
    "theme_id": "boutique",
    "version": 1,
    "display_name": "Boutique",
    "vertical": "boutique",
    "colors": {
        "background": "rgb(10, 10, 10)",
        "foreground": "rgb(255, 255, 255)",
        "label": "rgb(200, 200, 200)",
    },
    "preview": {
        "accent": "#aabbcc",
        "page_glow": "rgba(1, 2, 3, 0.5)",
        "glyph": "◆",
        "tagline": "Un tema de prueba.",
    },
}


def _write_theme(root, doc):
    folder = root / doc["theme_id"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "theme.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return folder


@pytest.fixture()
def temp_theme_root(tmp_path, monkeypatch):
    """Isolated theme library with only the base theme; always resets the cache."""
    root = tmp_path / "themes"
    base = dict(VALID_THEME_DOC, theme_id="base", display_name="Base", vertical=None)
    _write_theme(root, base)
    monkeypatch.setattr(engine, "THEME_ROOT", root)
    engine.clear_theme_cache()
    yield root
    engine.clear_theme_cache()


# --- built-in library ---


def test_builtin_themes_load_with_id_and_version():
    themes = {theme.theme_id: theme for theme in engine.list_themes()}
    assert set(themes) == BUILTIN_THEMES
    assert all(theme.version >= 1 for theme in themes.values())
    assert themes["base"].vertical is None


@pytest.mark.parametrize("product_id", sorted(ORIGINAL_PRODUCT_COLORS))
def test_catalog_default_colors_keep_original_values(product_id):
    background, foreground, label = ORIGINAL_PRODUCT_COLORS[product_id]
    colors = get_product(product_id).default_colors
    assert (colors.background, colors.foreground, colors.label) == (background, foreground, label)


def test_preview_tokens_keep_original_values():
    gym = get_preview_theme("gym")
    assert (gym.accent, gym.glyph) == ("#ff5c35", "▲")
    assert gym.page_glow == "rgba(255, 92, 53, 0.20)"
    unknown = get_preview_theme("does-not-exist")
    assert (unknown.accent, unknown.glyph, unknown.tagline) == (
        "#9aa4b2",
        "●",
        "Tu pase digital, siempre contigo.",
    )


# --- resolution cascade ---


def test_get_theme_unknown_raises():
    with pytest.raises(engine.UnknownThemeError):
        engine.get_theme("does-not-exist")


def test_resolve_theme_cascades_id_then_vertical_then_base():
    assert engine.resolve_theme(theme_id="gym").theme_id == "gym"
    assert engine.resolve_theme(theme_id="does-not-exist", vertical="gym").theme_id == "gym"
    assert engine.resolve_theme(theme_id="does-not-exist", vertical="also-unknown").theme_id == "base"
    assert engine.resolve_theme().theme_id == "base"


def test_color_variants_apply_per_product():
    loyalty = engine.get_theme("loyalty")
    assert loyalty.colors_for("coupon").background == "rgb(200, 16, 46)"
    assert loyalty.colors_for("loyalty_card").background == "rgb(22, 33, 46)"
    assert loyalty.colors_for(None) == loyalty.colors


# --- asset fallback chain ---


def test_theme_folder_asset_wins_over_generic(temp_theme_root):
    doc = dict(VALID_THEME_DOC)
    folder = _write_theme(temp_theme_root, doc)
    Image.new("RGB", (29, 29), (9, 9, 9)).save(folder / "icon.png")
    engine.clear_theme_cache()
    theme = engine.get_theme("boutique")
    assert engine.resolve_asset(theme, "icon.png") == folder / "icon.png"
    # missing files fall through to the generic library
    assert engine.resolve_asset(theme, "logo.png") == engine.GENERIC_ASSET_DIR / "logo.png"
    assert engine.resolve_asset(theme, "strip-store.png") is None


def test_base_theme_falls_back_to_generic_assets():
    base = engine.get_theme("base")
    assert engine.resolve_asset(base, "icon.png") == engine.GENERIC_ASSET_DIR / "icon.png"
    assert engine.resolve_asset(base, "strip-event.png") is None


def test_builtin_theme_resolves_legacy_vertical_assets():
    gym = engine.get_theme("gym")
    assert engine.resolve_asset(gym, "icon.png") == engine.LEGACY_VERTICAL_ROOT / "gym" / "icon.png"


# --- theme document validation ---


@pytest.mark.parametrize(
    "mutation",
    [
        {"colors": {"background": "#101010", "foreground": "rgb(255, 255, 255)", "label": "rgb(1, 1, 1)"}},
        {"colors": {"background": "rgb(999, 0, 0)", "foreground": "rgb(255, 255, 255)", "label": "rgb(1, 1, 1)"}},
        {"version": 0},
        {"version": "1"},
        {"display_name": " "},
        {"unexpected_key": True},
        {"preview": {"accent": "red", "page_glow": "rgba(1, 2, 3, 0.5)", "glyph": "x", "tagline": "t"}},
        {"preview": {"accent": "#aabbcc", "page_glow": "rgba(1, 2, 3, 0.5)", "glyph": "x"}},
        {"color_variants": {"coupon": {"background": "rgb(0, 0, 0)"}}},
    ],
)
def test_invalid_theme_documents_are_rejected(temp_theme_root, mutation):
    _write_theme(temp_theme_root, {**VALID_THEME_DOC, **mutation})
    engine.clear_theme_cache()
    with pytest.raises(ThemeValidationError):
        engine.list_themes()


def test_theme_id_must_match_folder_name(temp_theme_root):
    folder = temp_theme_root / "misnamed"
    folder.mkdir()
    (folder / "theme.json").write_text(json.dumps(VALID_THEME_DOC), encoding="utf-8")
    engine.clear_theme_cache()
    with pytest.raises(ThemeValidationError, match="must match its folder"):
        engine.list_themes()


def test_wrong_size_asset_is_rejected(temp_theme_root):
    folder = _write_theme(temp_theme_root, VALID_THEME_DOC)
    Image.new("RGB", (30, 30)).save(folder / "icon.png")
    engine.clear_theme_cache()
    with pytest.raises(ThemeValidationError, match="30x30"):
        engine.list_themes()


def test_unknown_asset_name_is_rejected(temp_theme_root):
    folder = _write_theme(temp_theme_root, VALID_THEME_DOC)
    Image.new("RGB", (29, 29)).save(folder / "logo2x.png")
    engine.clear_theme_cache()
    with pytest.raises(ThemeValidationError, match="unexpected asset"):
        engine.list_themes()


def test_missing_base_theme_is_rejected(temp_theme_root, monkeypatch):
    empty = temp_theme_root.parent / "empty-themes"
    empty.mkdir()
    monkeypatch.setattr(engine, "THEME_ROOT", empty)
    engine.clear_theme_cache()
    with pytest.raises(ThemeValidationError, match="base"):
        engine.list_themes()


# --- Apple Wallet adapter ---


def test_adapter_bundles_required_assets_and_style_strips():
    gym = engine.get_theme("gym")
    store = bundle_asset_files(gym, pass_style="storeCard")
    assert {"icon.png", "icon@2x.png", "logo.png", "logo@2x.png", "strip.png", "strip@2x.png"} == set(store)
    event = bundle_asset_files(gym, pass_style="eventTicket")
    assert event["strip.png"] == (engine.LEGACY_VERTICAL_ROOT / "gym" / "strip-event.png").read_bytes()
    boarding = bundle_asset_files(engine.get_theme("romantic"), pass_style="boardingPass")
    assert "strip.png" not in boarding


def test_adapter_skips_strip_when_photo_provides_it():
    files = bundle_asset_files(engine.get_theme("gym"), pass_style="storeCard", include_strip=False)
    assert "strip.png" not in files


def test_adapter_maps_brand_colors_to_wallet_keys():
    assert wallet_colors(engine.get_theme("loyalty"), "coupon") == {
        "backgroundColor": "rgb(200, 16, 46)",
        "foregroundColor": "rgb(255, 255, 255)",
        "labelColor": "rgb(255, 214, 165)",
    }


# --- builder hardening + issued-theme reference ---


def _build(item_extra=None):
    item = {
        "id": "11111111-2222-3333-4444-555555555555",
        "kind": "b2b_pass",
        "tenant_name": "Studio Prueba",
        "product_id": "gym_membership",
        "fields": {"member_name": "Ana"},
        **(item_extra or {}),
    }
    return build_b2b_pass_json(
        item,
        pass_type_identifier="pass.com.example.datepass",
        team_identifier="TESTTEAM99",
        organization_name="DatePass Test Org",
        api_base_url="https://example.com/prod",
    )


def test_builder_rejects_malformed_stored_color_override():
    with pytest.raises(ValueError, match="colors.background"):
        _build({"colors": {"background": "#101010"}})


def test_builder_accepts_valid_color_override():
    pass_json = _build({"colors": {"background": "rgb(1, 2, 3)"}})
    assert pass_json["backgroundColor"] == "rgb(1, 2, 3)"
    assert pass_json["foregroundColor"] == "rgb(255, 255, 255)"  # default preserved


def test_pass_json_uses_issued_theme_colors(temp_theme_root):
    _write_theme(temp_theme_root, VALID_THEME_DOC)
    engine.clear_theme_cache()
    pass_json = _build({"theme_id": "boutique"})
    assert pass_json["backgroundColor"] == "rgb(10, 10, 10)"
    assert pass_json["labelColor"] == "rgb(200, 200, 200)"
    # explicit per-pass overrides still win over the theme
    override = _build({"theme_id": "boutique", "colors": {"background": "rgb(1, 2, 3)"}})
    assert override["backgroundColor"] == "rgb(1, 2, 3)"


def test_pass_json_without_theme_reference_keeps_product_defaults():
    pass_json = _build()
    product = get_product("gym_membership")
    assert pass_json["backgroundColor"] == product.default_colors.background
    assert pass_json["labelColor"] == product.default_colors.label


def test_created_pass_records_issued_theme(monkeypatch):
    from fastapi.testclient import TestClient

    import app.main as main

    class FakeRepo:
        def __init__(self):
            self.items = {}

        def create(self, item):
            self.items[item["id"]] = item.copy()
            return item

        def get(self, item_id):
            item = self.items.get(item_id)
            return item.copy() if item else None

        def set_pass_key(self, item_id, key):
            self.items[item_id]["pass_s3_key"] = key

    class FakeWallet:
        def generate_and_store(self, payload):
            return f"passes/{payload['id']}/b2b.pkpass"

    repo = FakeRepo()
    monkeypatch.setattr(main, "repo", repo)
    monkeypatch.setattr(main, "wallet", FakeWallet())
    monkeypatch.setattr(main, "get_wallet_secret", lambda: {"creator_api_key": "correct-key"})
    client = TestClient(main.app)

    tenant = client.post(
        "/api/b2b/tenants",
        json={"name": "Studio Prueba", "vertical": "pilates"},
        headers={"X-DatePass-Creator-Key": "correct-key"},
    ).json()
    created = client.post(
        "/api/b2b/passes",
        json={"product_id": "pilates_membership", "fields": {"member_name": "Ana"}},
        headers={"X-Tenant-Id": tenant["tenant_id"], "X-Tenant-Key": tenant["api_key"]},
    )
    assert created.status_code == 200
    item = repo.items[created.json()["id"]]
    assert item["theme_id"] == "pilates"
    assert item["theme_version"] == 1
