import hashlib
import io
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

os.environ.setdefault("TABLE_NAME", "test-table")
os.environ.setdefault("BUCKET_NAME", "test-bucket")
os.environ.setdefault("WALLET_SECRET_ARN", "test-secret")
os.environ.setdefault("API_BASE_URL", "https://example.com/prod")
os.environ.setdefault("AWS_REGION", "us-east-1")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import app.wallet_pass as wallet_pass
from app.b2b_pass import build_b2b_pass_json, validate_product_fields
from app.b2b_catalog import get_product

IDENTIFIERS = {
    "pass_type_identifier": "pass.com.example.datepass",
    "team_identifier": "TESTTEAM99",
    "organization_name": "DatePass Test Org",
    "api_base_url": "https://example.com/prod",
}


def make_item(product_id, fields, **extra):
    return {
        "id": "11111111-2222-3333-4444-555555555555",
        "kind": "b2b_pass",
        "tenant_id": "tenant-abc",
        "tenant_name": "Studio Prueba",
        "product_id": product_id,
        "fields": fields,
        **extra,
    }


def build(product_id, fields, **extra):
    return build_b2b_pass_json(
        make_item(product_id, fields, **extra),
        pass_type_identifier=IDENTIFIERS["pass_type_identifier"],
        team_identifier=IDENTIFIERS["team_identifier"],
        organization_name=IDENTIFIERS["organization_name"],
        api_base_url=IDENTIFIERS["api_base_url"],
    )


def test_store_card_membership_shape():
    pass_json = build("pilates_membership", {"member_name": "Ana Torres", "tier": "Unlimited"})
    assert pass_json["formatVersion"] == 1
    assert pass_json["serialNumber"] == "11111111-2222-3333-4444-555555555555"
    assert pass_json["logoText"] == "Studio Prueba"
    assert "storeCard" in pass_json
    primary = pass_json["storeCard"]["primaryFields"]
    assert primary[0] == {"key": "member_name", "label": "MIEMBRO", "value": "Ana Torres"}
    back_keys = {field["key"] for field in pass_json["storeCard"]["backFields"]}
    assert {"terms", "serial"} <= back_keys


def test_default_barcode_uses_serial_and_custom_message_wins():
    default = build("loyalty_card", {"member_name": "Ana", "balance": "120"})
    assert default["barcodes"][0]["message"] == default["serialNumber"]
    custom = build("loyalty_card", {"member_name": "Ana", "balance": "120"}, barcode_message="MEMBER-0042")
    assert custom["barcodes"][0]["message"] == "MEMBER-0042"


def test_event_ticket_iso_date_gets_wallet_date_styles():
    pass_json = build(
        "event_ticket",
        {"event_name": "Noche de Gala", "attendee_name": "Ana", "event_date": "2026-08-01T20:00:00-06:00"},
    )
    date_field = next(f for f in pass_json["eventTicket"]["secondaryFields"] if f["key"] == "event_date")
    assert date_field["dateStyle"] == "PKDateStyleMedium"


def test_free_form_date_values_stay_plain_text():
    # "Todos los marTes" contiene una T pero no es ISO; sin ISO no hay dateStyle
    pass_json = build("pilates_membership", {"member_name": "Ana", "next_class": "Todos los martes"})
    field = next(f for f in pass_json["storeCard"]["secondaryFields"] if f["key"] == "next_class")
    assert "dateStyle" not in field
    # ISO sin offset tampoco recibe dateStyle (Wallet exige zona horaria)
    pass_json = build("gym_day_pass", {"member_name": "Ana", "event_date": "2026-08-01T09:00"})
    field = next(f for f in pass_json["eventTicket"]["secondaryFields"] if f["key"] == "event_date")
    assert "dateStyle" not in field


def test_builder_rejects_malformed_expiration_date():
    with pytest.raises(ValueError, match="expiration_date"):
        build("coupon", {"offer": "2x1"}, expiration_date="31/12/2026")


def test_coupon_style_and_expiration():
    pass_json = build(
        "coupon",
        {"offer": "2x1 en clases"},
        expiration_date="2026-12-31T23:59:00-06:00",
    )
    assert "coupon" in pass_json
    assert pass_json["expirationDate"] == "2026-12-31T23:59:00-06:00"


def test_boarding_pass_style_includes_transit_type():
    pass_json = build(
        "datepass_invitation",
        {"recipient_name": "Coco", "event_date": "2026-08-01T20:00:00-06:00", "place": "Nolitas"},
    )
    assert pass_json["boardingPass"]["transitType"] == "PKTransitTypeGeneric"
    assert "expirationDate" not in pass_json


MINIMAL_FIELDS = {
    "datepass_invitation": {"recipient_name": "Coco", "event_date": "2026-08-01T20:00:00-06:00", "place": "Nolitas"},
    "datepass_completed": {"title": "Nuestra Primera Cita", "couple": "Franco + Coco"},
    "pilates_membership": {"member_name": "Ana Torres", "next_class": "Lun 7:00 am"},
    "pilates_class_pack": {"member_name": "Ana Torres", "remaining": "8 de 10"},
    "gym_membership": {"member_name": "Ana Torres", "checkins": "12 este mes"},
    "gym_day_pass": {"member_name": "Ana Torres", "event_date": "2026-08-01T09:00:00-06:00"},
    "wellness_package": {"member_name": "Ana Torres", "remaining": "5", "treatment": "Facial premium"},
    "event_ticket": {"event_name": "Noche de Gala", "attendee_name": "Ana Torres", "zone": "VIP"},
    "coupon": {"offer": "2x1 en clases"},
    "loyalty_card": {"member_name": "Ana Torres", "balance": "1,250"},
}


@pytest.mark.parametrize("product_id", sorted(MINIMAL_FIELDS))
def test_every_product_builds_structurally_valid_pass_json(product_id):
    product = get_product(product_id)
    pass_json = build(product_id, MINIMAL_FIELDS[product_id])

    style_key = product.pass_style.value
    assert style_key in pass_json
    assert pass_json["backgroundColor"] == product.default_colors.background
    assert pass_json["foregroundColor"] == product.default_colors.foreground
    assert pass_json["labelColor"] == product.default_colors.label
    assert pass_json["serialNumber"]
    assert pass_json["description"]
    assert pass_json["logoText"] == "Studio Prueba"
    if product.supports_barcode:
        assert pass_json["barcodes"][0]["format"] == "PKBarcodeFormatQR"
    style_dict = pass_json[style_key]
    back_keys = {field["key"] for field in style_dict["backFields"]}
    assert "serial" in back_keys


def test_empty_field_buckets_are_omitted():
    pass_json = build("loyalty_card", {"member_name": "Ana", "balance": "10"})
    assert "secondaryFields" not in pass_json["storeCard"]  # tier not provided
    assert "auxiliaryFields" not in pass_json["storeCard"]


def test_zone_length_caps_reject_oversized_values():
    with pytest.raises(ValueError, match="primary zone"):
        build("gym_membership", {"member_name": "N" * 41})
    with pytest.raises(ValueError, match="header zone"):
        build("loyalty_card", {"member_name": "Ana", "balance": "9" * 15})
    # back fields stay generous
    pass_json = build("gym_membership", {"member_name": "Ana", "benefits": "B" * 400})
    benefits = next(f for f in pass_json["storeCard"]["backFields"] if f["key"] == "benefits")
    assert len(benefits["value"]) == 400


def test_missing_required_field_raises():
    with pytest.raises(ValueError, match="Missing required"):
        build("pilates_class_pack", {"member_name": "Ana"})  # falta remaining


def test_unknown_field_key_rejected():
    with pytest.raises(ValueError, match="not part of product"):
        validate_product_fields(get_product("gym_membership"), {"member_name": "Ana", "hacked": "x"})


# --- Signed .pkpass bundle with an ephemeral self-signed certificate (no real secrets) ---


def _self_signed_secret():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DatePass Local Test Signer")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return {
        "pass_type_identifier": IDENTIFIERS["pass_type_identifier"],
        "team_identifier": IDENTIFIERS["team_identifier"],
        "organization_name": IDENTIFIERS["organization_name"],
        "certificate_pem": cert_pem,
        "private_key_pem": key_pem,
        "private_key_password": None,
        "wwdr_certificate_pem": cert_pem,
        "creator_api_key": "test-creator-key",
    }


def test_b2b_pkpass_bundle_is_zip_with_valid_manifest_and_signature(monkeypatch):
    monkeypatch.setattr(wallet_pass, "get_wallet_secret", _self_signed_secret)
    service = wallet_pass.WalletPassService()
    bundle = service.build_pkpass(make_item("gym_membership", {"member_name": "Ana Torres"}))

    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        names = set(archive.namelist())
        assert {"pass.json", "manifest.json", "signature", "icon.png", "logo.png"} <= names
        pass_json = json.loads(archive.read("pass.json"))
        manifest = json.loads(archive.read("manifest.json"))
        signature = archive.read("signature")
        assert "storeCard" in pass_json
        assert manifest["pass.json"] == hashlib.sha1(archive.read("pass.json"), usedforsecurity=False).hexdigest()
        assert "signature" not in manifest and "manifest.json" not in manifest
        assert signature.startswith(b"\x30")  # DER PKCS#7 SignedData
        # gym vertical ships strip assets for storeCard, hashed in the manifest
        assert {"strip.png", "strip@2x.png"} <= names
        assert manifest["strip.png"] == hashlib.sha1(archive.read("strip.png"), usedforsecurity=False).hexdigest()


def test_boarding_pass_bundle_has_no_strip(monkeypatch):
    monkeypatch.setattr(wallet_pass, "get_wallet_secret", _self_signed_secret)
    service = wallet_pass.WalletPassService()
    bundle = service.build_pkpass(
        make_item("datepass_invitation", MINIMAL_FIELDS["datepass_invitation"])
    )
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        assert "strip.png" not in archive.namelist()


def test_user_photo_strip_wins_over_vertical_placeholder(monkeypatch):
    # datepass_completed (eventTicket, romantic vertical) with an uploaded JPEG:
    # the couple's photo must not be covered by the placeholder strip.png
    monkeypatch.setattr(wallet_pass, "get_wallet_secret", _self_signed_secret)
    service = wallet_pass.WalletPassService()
    item = make_item("datepass_completed", MINIMAL_FIELDS["datepass_completed"])
    item["photo_assets"] = {"strip.jpg": b"\xff\xd8\xff fake-jpeg"}
    bundle = service.build_pkpass(item)
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        names = set(archive.namelist())
        assert "strip.jpg" in names
        assert "strip.png" not in names and "strip@2x.png" not in names


def test_strip_assets_have_style_specific_sizes():
    from PIL import Image

    from app.wallet_pass import VERTICAL_ASSET_DIR

    gym = VERTICAL_ASSET_DIR / "gym"
    assert Image.open(gym / "strip-store.png").size == (375, 144)
    assert Image.open(gym / "strip-store@2x.png").size == (750, 288)
    assert Image.open(gym / "strip-event.png").size == (375, 98)
    assert Image.open(gym / "strip-event@2x.png").size == (750, 196)
