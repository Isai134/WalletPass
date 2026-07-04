from __future__ import annotations

"""Pure pass.json builders for B2B catalog products.

No AWS clients here: callers inject the Apple identifiers so these builders
can be exercised in tests without Secrets Manager or the network.
"""

from typing import Any

from .b2b_catalog import PassProduct, get_product

_DATE_FIELD_KEYS = {"event_date", "expires", "member_since"}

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
    allowed = {spec.key for spec in product.field_schema}
    cleaned: dict[str, str] = {}
    for key, value in fields.items():
        if key not in allowed:
            raise ValueError(f"Field {key!r} is not part of product {product.product_id!r}")
        text = str(value).strip()
        if text:
            cleaned[key] = text
    missing = [spec.key for spec in product.field_schema if spec.required and not cleaned.get(spec.key)]
    if missing:
        raise ValueError(f"Missing required fields for {product.product_id!r}: {', '.join(missing)}")
    return cleaned


def _wallet_field(spec_key: str, label: str, value: str) -> dict[str, str]:
    field: dict[str, str] = {"key": spec_key, "label": label, "value": value}
    if spec_key in _DATE_FIELD_KEYS and "T" in value:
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
        style_dict["backFields"].append({"key": "terms", "label": "TERMS", "value": terms})
    style_dict["backFields"].append({"key": "serial", "label": "SERIAL NUMBER", "value": item["id"]})

    colors = item.get("colors") or {}
    pass_json: dict[str, Any] = {
        "formatVersion": 1,
        "passTypeIdentifier": pass_type_identifier,
        "teamIdentifier": team_identifier,
        "organizationName": organization_name,
        "serialNumber": item["id"],
        "description": f"{item.get('tenant_name') or organization_name} {product.display_name}",
        "logoText": item.get("tenant_name") or product.display_name,
        "backgroundColor": colors.get("background", product.default_colors.background),
        "foregroundColor": colors.get("foreground", product.default_colors.foreground),
        "labelColor": colors.get("label", product.default_colors.label),
        product.pass_style.value: {bucket: fields_ for bucket, fields_ in style_dict.items() if fields_},
    }
    if product.pass_style.value == "boardingPass":
        pass_json[product.pass_style.value]["transitType"] = "PKTransitTypeGeneric"

    if product.supports_barcode:
        message = str(item.get("barcode_message") or item["id"]).strip()
        pass_json["barcodes"] = [
            {
                "format": "PKBarcodeFormatQR",
                "message": message,
                "messageEncoding": "iso-8859-1",
                "altText": product.display_name,
            }
        ]
    if product.supports_expiration and item.get("expiration_date"):
        pass_json["expirationDate"] = item["expiration_date"]
    if item.get("relevant_date"):
        pass_json["relevantDate"] = item["relevant_date"]
    return pass_json
