from __future__ import annotations

"""Pure pass.json builders for B2B catalog products.

No AWS clients here: callers inject the Apple identifiers so these builders
can be exercised in tests without Secrets Manager or the network.
"""

from datetime import datetime
from typing import Any

from .b2b_catalog import LOCATION_VALUE_MAX, PassProduct, get_product
from .branding import require_wallet_rgb, resolve_theme

_DATE_FIELD_KEYS = {"event_date", "expires", "member_since", "next_class", "next_appointment"}


def _is_wallet_datetime(value: str) -> bool:
    """PassKit dates must be ISO 8601 / W3C with a timezone offset."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None

_LOCATION_BUCKETS = ("headerFields", "primaryFields", "secondaryFields", "auxiliaryFields", "backFields")

_LOCATION_MAP = {
    "header": "headerFields",
    "primary": "primaryFields",
    "secondary": "secondaryFields",
    "auxiliary": "auxiliaryFields",
    "back": "backFields",
}


def validate_product_fields(product: PassProduct, fields: dict[str, Any]) -> dict[str, str]:
    """Return cleaned string fields; raise ValueError when a required field is missing."""
    specs = {spec.key: spec for spec in product.field_schema}
    cleaned: dict[str, str] = {}
    for key, value in fields.items():
        spec = specs.get(key)
        if spec is None:
            raise ValueError(f"Field {key!r} is not part of product {product.product_id!r}")
        text = str(value).strip()
        if not text:
            continue
        max_length = LOCATION_VALUE_MAX[spec.location]
        if len(text) > max_length:
            raise ValueError(f"Field {key!r} exceeds {max_length} characters for its {spec.location} zone")
        cleaned[key] = text
    missing = [spec.key for spec in product.field_schema if spec.required and not cleaned.get(spec.key)]
    if missing:
        raise ValueError(f"Missing required fields for {product.product_id!r}: {', '.join(missing)}")
    return cleaned


def _wallet_field(spec_key: str, label: str, value: str) -> dict[str, str]:
    field: dict[str, str] = {"key": spec_key, "label": label, "value": value}
    # free-form values ("Todos los martes") stay plain text; only real ISO
    # datetimes get Wallet date formatting
    if spec_key in _DATE_FIELD_KEYS and _is_wallet_datetime(value):
        field["dateStyle"] = "PKDateStyleMedium"
        field["timeStyle"] = "PKDateStyleShort"
    return field


def build_b2b_pass_json(
    item: dict[str, Any],
    *,
    pass_type_identifier: str,
    team_identifier: str,
    organization_name: str,
    api_base_url: str,
) -> dict[str, Any]:
    product = get_product(item["product_id"])
    fields = validate_product_fields(product, item.get("fields", {}))

    style_dict: dict[str, list[dict[str, str]]] = {bucket: [] for bucket in _LOCATION_BUCKETS}
    for spec in product.field_schema:
        value = fields.get(spec.key)
        if not value:
            continue
        style_dict[_LOCATION_MAP[spec.location]].append(_wallet_field(spec.key, spec.label, value))

    terms = str(item.get("terms") or product.default_terms).strip()
    back_keys = {field["key"] for field in style_dict["backFields"]}
    if terms and "terms" not in back_keys:
        terms_label = "TERMS" if product.vertical == "romantic" else "TÉRMINOS"
        style_dict["backFields"].append({"key": "terms", "label": terms_label, "value": terms})
    style_dict["backFields"].append({"key": "serial", "label": "SERIAL NUMBER", "value": item["id"]})

    snapshot = item.get("brand_snapshot") if isinstance(item.get("brand_snapshot"), dict) else None
    colors = (snapshot.get("colors") if snapshot else item.get("colors")) or {}
    # Legacy records keep the original theme-id resolution. New records read
    # their immutable snapshot so a tenant edit cannot alter regeneration.
    theme_colors = resolve_theme(theme_id=item.get("theme_id"), vertical=product.vertical).colors_for(product.product_id)

    def _color(key: str, default: str) -> str:
        # the API layer already rejects malformed colors; re-checking here
        # keeps a bad stored value out of the signed pass.json
        value = str(colors.get(key) or "").strip()
        return require_wallet_rgb(value, f"colors.{key}") if value else default

    logo_text = (
        str(snapshot.get("logo_text") or "").strip()
        if snapshot and "logo_text" in snapshot
        else str(item.get("tenant_name") or product.display_name).strip()
    )
    pass_json: dict[str, Any] = {
        "formatVersion": 1,
        "passTypeIdentifier": pass_type_identifier,
        "teamIdentifier": team_identifier,
        "organizationName": organization_name,
        "serialNumber": item["id"],
        "description": f"{item.get('tenant_name') or organization_name} {product.display_name}",
        "backgroundColor": _color("background", theme_colors.background),
        "foregroundColor": _color("foreground", theme_colors.foreground),
        "labelColor": _color("label", theme_colors.label),
        product.pass_style.value: {bucket: fields_ for bucket, fields_ in style_dict.items() if fields_},
    }
    if logo_text:
        pass_json["logoText"] = logo_text
    if product.pass_style.value == "boardingPass":
        pass_json[product.pass_style.value]["transitType"] = "PKTransitTypeGeneric"

    if product.supports_barcode:
        message = str(item.get("barcode_message") or item["id"]).strip()
        pass_json["barcodes"] = [
            {
                "format": "PKBarcodeFormatQR",
                "message": message,
                "messageEncoding": "iso-8859-1",
                # rendered under the code; a short id helps staff more than a product name
                "altText": item["id"][:8].upper(),
            }
        ]
    for source_key, pass_key, allowed in (
        ("expiration_date", "expirationDate", product.supports_expiration),
        ("relevant_date", "relevantDate", True),
    ):
        value = str(item.get(source_key) or "").strip()
        if not value or not allowed:
            continue
        if not _is_wallet_datetime(value):
            raise ValueError(f"{source_key} must be an ISO 8601 datetime with timezone offset")
        pass_json[pass_key] = value
    return pass_json
