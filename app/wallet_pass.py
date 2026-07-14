from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import logging
import uuid
import zipfile
from pathlib import Path
from typing import Any

import boto3
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs7

from .b2b_catalog import UnknownProductError, get_product
from .b2b_pass import build_b2b_pass_json
from .branding import resolve_theme
from .branding.adapters import apple_wallet
from .branding.validation import ASSET_SIZES
from .config import get_settings, get_wallet_secret
from .datepass_templates import get_template

ASSET_DIR = Path(__file__).parent / "assets"
VERTICAL_ASSET_DIR = ASSET_DIR / "verticals"
logger = logging.getLogger("datepass.wallet")


class WalletPassService:
    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self.s3 = boto3.client("s3", region_name=settings.aws_region)

    def _build_pass_json(self, invitation: dict[str, Any]) -> dict[str, Any]:
        if invitation.get("kind") == "b2b_pass":
            secret = get_wallet_secret()
            return build_b2b_pass_json(
                invitation,
                pass_type_identifier=secret["pass_type_identifier"],
                team_identifier=secret["team_identifier"],
                organization_name=secret["organization_name"],
                api_base_url=self.settings.api_base_url,
            )
        if invitation.get("kind") == "memory":
            return self._build_memory_pass_json(invitation)
        if invitation.get("kind") == "datepass" and invitation.get("status") == "completed":
            return self._build_completed_pass_json(invitation)

        secret = get_wallet_secret()
        invitation_id = invitation["id"]
        status = invitation["status"]
        template = get_template(invitation.get("template_id"))
        status_display = {
            "pending": "Waiting for Confirmation",
            "pending_payment": "Awaiting Payment",
            "pending_response": "Waiting for Answer",
            "accepted": "Confirmed",
            "declined": "Declined",
            "change_requested": "Change Requested",
            "completed": "Completed",
        }.get(status, status.replace("_", " ").title())
        public_url = (
            f"{self.settings.api_base_url}/d/{invitation_id}/{invitation['recipient_token']}"
            if invitation.get("recipient_token")
            else f"{self.settings.api_base_url}/accept/{invitation_id}"
        )
        status_url = f"{self.settings.api_base_url}/status/{invitation_id}"
        decline_url = f"{self.settings.api_base_url}/decline/{invitation_id}"

        return {
            "formatVersion": 1,
            "passTypeIdentifier": secret["pass_type_identifier"],
            "teamIdentifier": secret["team_identifier"],
            "organizationName": secret["organization_name"],
            "serialNumber": invitation_id,
            "description": "DatePass romantic invitation",
            "logoText": "DatePass",
            "backgroundColor": template.background,
            "foregroundColor": template.foreground,
            "labelColor": template.label,
            "relevantDate": invitation["invitation_date"],
            "barcodes": [
                {
                    "format": "PKBarcodeFormatQR",
                    "message": public_url,
                    "messageEncoding": "iso-8859-1",
                    "altText": "Scan to respond",
                }
            ],
            "boardingPass": {
                "transitType": "PKTransitTypeGeneric",
                "headerFields": [
                    {"key": "flight", "label": "DATEPASS", "value": template.name.upper()}
                ],
                "primaryFields": [
                    {"key": "origin", "label": "FROM", "value": template.origin},
                    {"key": "destination", "label": "TO", "value": template.destination},
                ],
                "secondaryFields": [
                    {"key": "passenger", "label": "PASSENGER", "value": invitation["recipient_name"]},
                    {"key": "departure", "label": "DEPARTURE", "value": invitation["invitation_date"], "dateStyle": "PKDateStyleMedium", "timeStyle": "PKDateStyleShort"},
                ],
                "auxiliaryFields": [
                    {"key": "creator", "label": "WITH", "value": invitation.get("creator_name", "DatePass")},
                    {"key": "status", "label": "STATUS", "value": status_display},
                ],
                "backFields": [
                    {"key": "place", "label": "PLACE", "value": invitation["place"]},
                    {"key": "message", "label": "MESSAGE", "value": invitation.get("message", "") or "A premium invitation, made with code."},
                    {"key": "status_url", "label": "CHECK STATUS", "value": status_url},
                    {"key": "decline_url", "label": "DECLINE INVITATION", "value": decline_url},
                    {"key": "privacy", "label": "PRIVACY", "value": "This pass contains a private invitation. Share it only with its intended passenger."},
                ],
            },
        }

    def _build_completed_pass_json(self, datepass: dict[str, Any]) -> dict[str, Any]:
        secret = get_wallet_secret()
        template = get_template(datepass.get("template_id"))
        datepass_id = datepass["id"]
        title = datepass.get("completed_title") or "DatePass Completed"
        story = datepass.get("completed_message") or datepass.get("message", "")
        return {
            "formatVersion": 1,
            "passTypeIdentifier": secret["pass_type_identifier"],
            "teamIdentifier": secret["team_identifier"],
            "organizationName": secret["organization_name"],
            "serialNumber": datepass_id,
            "description": "DatePass Completed commemorative pass",
            "logoText": "DATEPASS COMPLETED",
            "backgroundColor": template.background,
            "foregroundColor": template.foreground,
            "labelColor": template.label,
            "relevantDate": datepass["invitation_date"],
            "eventTicket": {
                "headerFields": [
                    {"key": "status", "label": "STATUS", "value": "COMPLETED"}
                ],
                "primaryFields": [
                    {"key": "title", "label": "DATEPASS", "value": title.upper()}
                ],
                "secondaryFields": [
                    {"key": "couple", "label": "FOR", "value": f"{datepass.get('creator_name', 'Creator')} + {datepass['recipient_name']}"},
                    {
                        "key": "date",
                        "label": "DATE",
                        "value": datepass["invitation_date"],
                        "dateStyle": "PKDateStyleMedium",
                        "timeStyle": "PKDateStyleShort",
                    },
                ],
                "auxiliaryFields": [
                    {"key": "place", "label": "PLACE", "value": datepass["place"]}
                ],
                "backFields": [
                    {"key": "place_back", "label": "PLACE", "value": datepass["place"]},
                    {"key": "story", "label": "MEMORY", "value": story},
                    {"key": "serial", "label": "SERIAL NUMBER", "value": datepass_id},
                    {
                        "key": "share",
                        "label": "SHARE",
                        "value": f"{self.settings.api_base_url}/completed/{datepass_id}/{datepass['recipient_token']}",
                    },
                ],
            },
        }

    def _build_memory_pass_json(self, memory: dict[str, Any]) -> dict[str, Any]:
        secret = get_wallet_secret()
        memory_id = memory["id"]
        memory_number = int(memory.get("memory_number") or 1)
        title = memory.get("title") or "Our First Date"
        memory_date = memory["memory_date"]

        pass_json = {
            "formatVersion": 1,
            "passTypeIdentifier": secret["pass_type_identifier"],
            "teamIdentifier": secret["team_identifier"],
            "organizationName": secret["organization_name"],
            "serialNumber": memory_id,
            "description": "DatePass Memories commemorative date pass",
            "logoText": "DATEPASS MEMORIES",
            "backgroundColor": "rgb(48, 31, 76)",
            "foregroundColor": "rgb(255, 255, 255)",
            "labelColor": "rgb(230, 202, 255)",
            "eventTicket": {
                "headerFields": [
                    {"key": "memory_no", "label": "MEMORY", "value": f"#{memory_number:03d}"}
                ],
                "primaryFields": [
                    {"key": "title", "label": "DATEPASS MEMORIES", "value": title.upper()}
                ],
                "secondaryFields": [
                    {"key": "couple", "label": "FOR", "value": f"Franco + {memory['partner_name']}"},
                    {
                        "key": "date",
                        "label": "DATE",
                        "value": memory_date,
                        "dateStyle": "PKDateStyleMedium",
                        "timeStyle": "PKDateStyleShort",
                    },
                ],
                "auxiliaryFields": [
                    {"key": "place", "label": "PLACE", "value": memory["place"]}
                ],
                "backFields": [
                    {"key": "place_back", "label": "PLACE", "value": memory["place"]},
                    {"key": "story", "label": "OUR STORY", "value": memory["story"]},
                    {"key": "serial", "label": "SERIAL NUMBER", "value": memory_id},
                    {
                        "key": "note",
                        "label": "DATEPASS MEMORIES",
                        "value": "A private commemorative pass saved as an Apple Wallet memory.",
                    },
                ],
            },
        }
        if memory.get("show_barcode"):
            pass_json["barcodes"] = [
                {
                    "format": "PKBarcodeFormatQR",
                    "message": f"{self.settings.api_base_url}/status/{memory_id}",
                    "messageEncoding": "iso-8859-1",
                    "altText": f"Memory #{memory_number:03d}",
                }
            ]
        return pass_json

    @staticmethod
    def _decode_photo(photo_base64: str) -> bytes:
        if not photo_base64:
            return b""
        _, _, payload = photo_base64.partition(",")
        encoded = payload if payload else photo_base64
        try:
            return base64.b64decode(encoded, validate=True)
        except binascii.Error as exc:
            raise ValueError("photo_base64 must be valid base64") from exc

    @staticmethod
    def _photo_filename(photo: bytes) -> str:
        if photo.startswith(b"\x89PNG\r\n\x1a\n"):
            return "strip.png"
        if photo.startswith(b"\xff\xd8\xff"):
            return "strip.jpg"
        raise ValueError("photo_base64 must be a PNG or JPEG image")

    @staticmethod
    def _pass_photo_assets(invitation: dict[str, Any]) -> dict[str, bytes]:
        photo_assets = invitation.get("photo_assets")
        if photo_assets:
            return photo_assets
        decoded = WalletPassService._decode_photo(invitation.get("photo_base64", ""))
        if decoded:
            return {WalletPassService._photo_filename(decoded): decoded}
        return {}

    @staticmethod
    def _sha1(data: bytes) -> str:
        return hashlib.sha1(data, usedforsecurity=False).hexdigest()

    @staticmethod
    def _load_private_key(private_key_pem: str, password: str | None):
        password_bytes = password.encode("utf-8") if password else None
        return serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=password_bytes)

    @staticmethod
    def _sign_manifest(manifest_bytes: bytes) -> bytes:
        secret = get_wallet_secret()
        certificate = x509.load_pem_x509_certificate(secret["certificate_pem"].encode("utf-8"))
        wwdr_certificate = x509.load_pem_x509_certificate(secret["wwdr_certificate_pem"].encode("utf-8"))
        private_key = WalletPassService._load_private_key(secret["private_key_pem"], secret.get("private_key_password"))
        return (
            pkcs7.PKCS7SignatureBuilder()
            .set_data(manifest_bytes)
            .add_signer(certificate, private_key, hashes.SHA256())
            .add_certificate(wwdr_certificate)
            .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary])
        )

    @staticmethod
    def _b2b_product(invitation: dict[str, Any]):
        if invitation.get("kind") != "b2b_pass":
            return None
        try:
            return get_product(invitation.get("product_id", ""))
        except UnknownProductError:
            return None

    def _custom_brand_assets(self, invitation: dict[str, Any]) -> dict[str, bytes]:
        snapshot = invitation.get("brand_snapshot")
        refs = snapshot.get("assets") if isinstance(snapshot, dict) else None
        if not isinstance(refs, dict):
            return {}
        expected_prefix = f"brand-assets/{invitation.get('tenant_id', '')}/"
        output: dict[str, bytes] = {}
        for filename, key in refs.items():
            if filename not in ASSET_SIZES or not isinstance(key, str) or not key.startswith(expected_prefix):
                continue
            try:
                output[filename] = self.get_object_bytes(key)
            except Exception:
                # A missing/corrupt tenant asset must not block pass issuance;
                # the Apple adapter falls back to preset/base artwork per file.
                logger.exception(
                    "Unable to load tenant brand asset; using preset fallback",
                    extra={"tenant_id": invitation.get("tenant_id"), "asset_filename": filename},
                )
        return output

    def build_pkpass(self, invitation: dict[str, Any]) -> bytes:
        files: dict[str, bytes] = {
            "pass.json": json.dumps(self._build_pass_json(invitation), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        }
        photo_assets = self._pass_photo_assets(invitation)
        product = self._b2b_product(invitation)
        # items keep the theme they were issued with; older items and legacy
        # passes fall back to the vertical's theme, then to the base theme
        theme = resolve_theme(
            theme_id=invitation.get("theme_id"),
            vertical=product.vertical if product else None,
        )
        has_photo_strip = any(name.startswith("strip.") for name in photo_assets)
        has_photo_thumbnail = any(name.startswith("thumbnail.") for name in photo_assets)
        files.update(
            apple_wallet.bundle_asset_files(
                theme,
                pass_style=product.pass_style.value if product else None,
                include_strip=not has_photo_strip,
                include_thumbnail=not has_photo_thumbnail,
                custom_assets=self._custom_brand_assets(invitation),
            )
        )
        # User photos are content, not branding, and always win over theme art.
        files.update(photo_assets)

        manifest = {name: self._sha1(data) for name, data in sorted(files.items())}
        manifest_bytes = json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("utf-8")
        files["manifest.json"] = manifest_bytes
        files["signature"] = self._sign_manifest(manifest_bytes)

        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        return output.getvalue()

    def store_brand_assets(
        self,
        tenant_id: str,
        scope: str,
        assets: dict[str, bytes],
    ) -> dict[str, str]:
        """Store an immutable normalized asset set and return private refs."""
        asset_set_id = uuid.uuid4().hex
        refs: dict[str, str] = {}
        for filename, payload in assets.items():
            key = f"brand-assets/{tenant_id}/{scope}/{asset_set_id}/{filename}"
            self.s3.put_object(
                Bucket=self.settings.bucket_name,
                Key=key,
                Body=payload,
                ContentType="image/png",
                CacheControl="private, max-age=3600",
                ServerSideEncryption="AES256",
            )
            refs[filename] = key
        return refs

    def generate_and_store(self, invitation: dict[str, Any]) -> str:
        if invitation.get("kind") == "b2b_pass":
            filename = f"{invitation['product_id'].replace('_', '-')}.pkpass"
        elif invitation.get("kind") == "memory":
            filename = "datepass-memory.pkpass"
        elif invitation.get("kind") == "datepass" and invitation.get("status") == "completed":
            filename = "datepass-completed.pkpass"
        else:
            filename = "datepass.pkpass"
        key = f"passes/{invitation['id']}/{filename}"
        self.s3.put_object(
            Bucket=self.settings.bucket_name,
            Key=key,
            Body=self.build_pkpass(invitation),
            ContentType="application/vnd.apple.pkpass",
            ContentDisposition=f'attachment; filename="{filename}"',
            CacheControl="no-store, max-age=0",
            ServerSideEncryption="AES256",
        )
        return key

    def store_memory_photo(self, memory_id: str, photo: bytes, extension: str, content_type: str) -> str:
        key = f"memory-photos/{memory_id}/photo.{extension}"
        self.s3.put_object(
            Bucket=self.settings.bucket_name,
            Key=key,
            Body=photo,
            ContentType=content_type,
            CacheControl="private, max-age=3600",
            ServerSideEncryption="AES256",
        )
        return key

    def store_datepass_photo(self, datepass_id: str, index: int, photo: bytes, extension: str, content_type: str) -> str:
        key = f"datepass-photos/{datepass_id}/{index}.{extension}"
        self.s3.put_object(
            Bucket=self.settings.bucket_name,
            Key=key,
            Body=photo,
            ContentType=content_type,
            CacheControl="private, max-age=3600",
            ServerSideEncryption="AES256",
        )
        return key

    def create_download_url(self, pass_s3_key: str) -> str:
        filename = pass_s3_key.rsplit("/", 1)[-1]
        return self.s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.settings.bucket_name,
                "Key": pass_s3_key,
                "ResponseContentType": "application/vnd.apple.pkpass",
                "ResponseContentDisposition": f'attachment; filename="{filename}"',
            },
            ExpiresIn=self.settings.presigned_url_ttl_seconds,
        )

    def create_photo_url(self, photo_s3_key: str) -> str:
        return self.s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.settings.bucket_name,
                "Key": photo_s3_key,
            },
            ExpiresIn=self.settings.presigned_url_ttl_seconds,
        )

    def get_object_bytes(self, key: str) -> bytes:
        response = self.s3.get_object(Bucket=self.settings.bucket_name, Key=key)
        return response["Body"].read()
