from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

_RGB_PATTERN = re.compile(r"^rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)$")


class TenantCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    vertical: str = Field(min_length=2, max_length=40)
    contact_email: str = Field(default="", max_length=120)

    @field_validator("name", "vertical", "contact_email")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class TenantCreateResponse(BaseModel):
    tenant_id: str
    name: str
    vertical: str
    api_key: str  # returned exactly once; only a hash is stored


class PassColors(BaseModel):
    background: str = ""
    foreground: str = ""
    label: str = ""

    @field_validator("background", "foreground", "label")
    @classmethod
    def rgb_only(cls, value: str) -> str:
        value = value.strip()
        if value and not _RGB_PATTERN.match(value):
            raise ValueError("colors must use the rgb(r, g, b) format")
        return value


def _clean_fields(value: dict[str, str]) -> dict[str, str]:
    if len(value) > 20:
        raise ValueError("too many fields")
    cleaned = {}
    for key, item in value.items():
        key = key.strip()
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", key):
            raise ValueError(f"invalid field key: {key!r}")
        text = str(item).strip()
        if len(text) > 300:
            raise ValueError(f"field {key!r} exceeds 300 characters")
        cleaned[key] = text
    return cleaned


def _clean_wallet_date(value: str) -> str:
    """Wallet requires W3C/ISO 8601 dates with a timezone offset."""
    value = value.strip()
    if not value:
        return value
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("dates must be ISO 8601, for example 2026-12-31T23:59:00-06:00") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("dates must include a timezone offset")
    return value


class B2BPassCreate(BaseModel):
    product_id: str = Field(min_length=1, max_length=60)
    fields: dict[str, str] = Field(default_factory=dict)
    terms: str = Field(default="", max_length=1000)
    colors: PassColors | None = None
    barcode_message: str = Field(default="", max_length=300)
    expiration_date: str = Field(default="", max_length=40)
    relevant_date: str = Field(default="", max_length=40)

    @field_validator("fields")
    @classmethod
    def bounded_fields(cls, value: dict[str, str]) -> dict[str, str]:
        return _clean_fields(value)

    @field_validator("expiration_date", "relevant_date")
    @classmethod
    def wallet_dates(cls, value: str) -> str:
        return _clean_wallet_date(value)

    @field_validator("barcode_message")
    @classmethod
    def latin1_barcode(cls, value: str) -> str:
        value = value.strip()
        try:
            value.encode("iso-8859-1")
        except UnicodeEncodeError as exc:
            raise ValueError("barcode_message must be ISO-8859-1 encodable") from exc
        return value


class B2BPassResponse(BaseModel):
    id: str
    product_id: str
    tenant_id: str
    serial_number: str
    pass_url: str
    preview_url: str
    google_wallet_url: str = ""


class B2BPassUpdate(BaseModel):
    fields: dict[str, str] = Field(default_factory=dict)
    expiration_date: str = Field(default="", max_length=40)

    @field_validator("fields")
    @classmethod
    def bounded_fields(cls, value: dict[str, str]) -> dict[str, str]:
        return _clean_fields(value)

    @field_validator("expiration_date")
    @classmethod
    def wallet_dates(cls, value: str) -> str:
        return _clean_wallet_date(value)
