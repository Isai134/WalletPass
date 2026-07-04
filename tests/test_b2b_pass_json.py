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
    assert primary[0] == {"key": "member_name", "label": "MEMBER", "value": "Ana Torres"}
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
