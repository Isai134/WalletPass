from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from .b2b_catalog import UnknownProductError, get_product
from .config import get_google_wallet_secret, get_settings

_WALLET_SCOPE = "https://www.googleapis.com/auth/wallet_object.issuer"
_SAVE_AUDIENCE = "google"
_SAVE_URL = "https://pay.google.com/gp/v/save/"
_API_ROOT = "https://walletobjects.googleapis.com/walletobjects/v1"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _localized(value: object, language: str = "es-MX") -> dict[str, Any]:
    return {"defaultValue": {"language": language, "value": str(value or "")}}


def _rgb_to_hex(value: str, default: str = "#202124") -> str:
    match = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", value or "")
    if not match:
        return default
    channels = [max(0, min(255, int(channel))) for channel in match.groups()]
    return "#" + "".join(f"{channel:02X}" for channel in channels)


class GoogleWalletError(RuntimeError):
    pass


class GoogleWalletService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._access_token: str = ""
        self._access_token_expires_at = 0

    @property
    def enabled(self) -> bool:
        return bool(
            self.settings.google_wallet_secret_arn
            and self.settings.google_wallet_issuer_id
            and self.settings.google_wallet_class_id
        )

    @staticmethod
    def _sign_jwt(claims: dict[str, Any], secret: dict[str, str]) -> str:
        header = {"alg": "RS256", "typ": "JWT"}
        segments = [
            _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8")),
            _b64url(json.dumps(claims, separators=(",", ":"), ensure_ascii=False).encode("utf-8")),
        ]
        signing_input = ".".join(segments).encode("ascii")
        private_key = serialization.load_pem_private_key(secret["private_key"].encode("utf-8"), password=None)
        signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        return f"{segments[0]}.{segments[1]}.{_b64url(signature)}"

    def _token(self) -> str:
        now = int(time.time())
        if self._access_token and now < self._access_token_expires_at - 60:
            return self._access_token
        secret = get_google_wallet_secret()
        claims = {
            "iss": secret["client_email"],
            "scope": _WALLET_SCOPE,
            "aud": secret["token_uri"],
            "iat": now,
            "exp": now + 3600,
        }
        assertion = self._sign_jwt(claims, secret)
        body = urllib.parse.urlencode(
            {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}
        ).encode("ascii")
        request = urllib.request.Request(
            secret["token_uri"], body, {"Content-Type": "application/x-www-form-urlencoded"}, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                payload = json.loads(response.read())
        except (urllib.error.URLError, json.JSONDecodeError) as exc:
            raise GoogleWalletError(f"Unable to authenticate with Google Wallet: {exc}") from exc
        self._access_token = payload["access_token"]
        self._access_token_expires_at = now + int(payload.get("expires_in", 3600))
        return self._access_token

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"{_API_ROOT}{path}",
            data,
            {"Authorization": f"Bearer {self._token()}", "Content-Type": "application/json"},
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", "replace")
            try:
                details = json.loads(error_body)
            except json.JSONDecodeError:
                details = {"error": {"message": error_body}}
            return exc.code, details
        except urllib.error.URLError as exc:
            raise GoogleWalletError(f"Google Wallet API request failed: {exc}") from exc

    def _object_id(self, item: dict[str, Any]) -> str:
        suffix = re.sub(r"[^A-Za-z0-9._-]", "_", str(item["id"]))
        return f"{self.settings.google_wallet_issuer_id}.{suffix}"

    def build_generic_object(self, item: dict[str, Any]) -> dict[str, Any]:
        object_id = self._object_id(item)
        logo_uri = f"{self.settings.api_base_url}/assets/google-wallet/logo.png"
        title = str(item.get("tenant_name") or "DatePass")
        header = "DatePass"
        subheader = ""
        modules: list[dict[str, str]] = []
        barcode_value = str(item.get("barcode_message") or item["id"])
        background = "#30204C"

        if item.get("kind") == "b2b_pass":
            try:
                product = get_product(item["product_id"])
                header = product.display_name
                for spec in product.field_schema:
                    value = str((item.get("fields") or {}).get(spec.key) or "").strip()
                    if value:
                        if not subheader:
                            subheader = value
                        modules.append({"id": spec.key, "header": spec.label, "body": value})
                terms = str(item.get("terms") or product.default_terms).strip()
                if terms:
                    modules.append({"id": "terms", "header": "TÉRMINOS", "body": terms})
            except UnknownProductError:
                header = str(item.get("product_id") or "Pass")
            background = _rgb_to_hex(str((item.get("colors") or {}).get("background") or ""), "#202124")
        elif item.get("kind") == "memory":
            header = str(item.get("title") or "DatePass Memory")
            subheader = str(item.get("partner_name") or "")
            modules = [
                {"id": "date", "header": "DATE", "body": str(item.get("memory_date") or "")},
                {"id": "place", "header": "PLACE", "body": str(item.get("place") or "")},
                {"id": "story", "header": "OUR STORY", "body": str(item.get("story") or "")},
            ]
        else:
            header = str(item.get("completed_title") or "DatePass")
            subheader = str(item.get("recipient_name") or "")
            modules = [
                {"id": "status", "header": "STATUS", "body": str(item.get("status") or "").replace("_", " ").title()},
                {"id": "date", "header": "DATE", "body": str(item.get("invitation_date") or "")},
                {"id": "place", "header": "PLACE", "body": str(item.get("place") or "")},
                {"id": "message", "header": "MESSAGE", "body": str(item.get("completed_message") or item.get("message") or "")},
            ]

        generic_object: dict[str, Any] = {
            "id": object_id,
            "classId": self.settings.google_wallet_class_id,
            "state": "ACTIVE",
            "cardTitle": _localized(title),
            "header": _localized(header),
            "subheader": _localized(subheader or title),
            "hexBackgroundColor": background,
            "logo": {
                "sourceUri": {"uri": logo_uri},
                "contentDescription": _localized(f"{title} logo"),
            },
            "textModulesData": modules[:10],
            "barcode": {"type": "QR_CODE", "value": barcode_value, "alternateText": item["id"][:8].upper()},
        }
        expiration = str(item.get("expiration_date") or "").strip()
        if expiration:
            generic_object["validTimeInterval"] = {"end": {"date": expiration}}
        return generic_object

    def sync(self, item: dict[str, Any]) -> str:
        if not self.enabled:
            raise GoogleWalletError("Google Wallet is not configured")
        generic_object = self.build_generic_object(item)
        object_id = generic_object["id"]
        status, response = self._request("POST", "/genericObject", generic_object)
        if status == 409:
            status, response = self._request(
                "PATCH", f"/genericObject/{urllib.parse.quote(object_id, safe='.')}", generic_object
            )
        if status not in {200, 201}:
            message = response.get("error", {}).get("message", "Unknown Google Wallet error")
            raise GoogleWalletError(f"Google Wallet API returned {status}: {message}")
        return object_id

    def create_save_url(self, item: dict[str, Any]) -> str:
        object_id = self.sync(item)
        secret = get_google_wallet_secret()
        now = int(time.time())
        claims = {
            "iss": secret["client_email"],
            "aud": _SAVE_AUDIENCE,
            "typ": "savetowallet",
            "iat": now,
            "origins": [self.settings.api_base_url],
            "payload": {
                "genericObjects": [
                    {"id": object_id, "classId": self.settings.google_wallet_class_id}
                ]
            },
        }
        return _SAVE_URL + self._sign_jwt(claims, secret)
