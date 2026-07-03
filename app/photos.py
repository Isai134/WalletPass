from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

PHOTO_MAX_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class ValidatedPhoto:
    data: bytes
    content_type: str
    extension: str
    filename: str


def sanitize_filename(filename: str | None) -> str:
    value = (filename or "memory-photo").rsplit("/", 1)[-1].rsplit("\\", 1)[-1].strip()
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-")
    return value[:120] or "memory-photo"


def detect_image(data: bytes) -> tuple[str, str] | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
        return "image/png", "png"
    return None


def validate_photo(data: bytes, filename: str | None = None) -> ValidatedPhoto:
    if not data:
        raise ValueError("Photo file is required")
    if len(data) > PHOTO_MAX_BYTES:
        raise ValueError("Photo exceeds the 10 MB limit")
    detected = detect_image(data)
    if not detected:
        raise ValueError("Unsupported image format")
    content_type, extension = detected
    return ValidatedPhoto(
        data=data,
        content_type=content_type,
        extension=extension,
        filename=sanitize_filename(filename),
    )


def _center_crop(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    target_width, target_height = size
    width, height = image.size
    scale = max(target_width / width, target_height / height)
    resized = image.resize((round(width * scale), round(height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - target_width) // 2
    top = (resized.height - target_height) // 2
    return resized.crop((left, top, left + target_width, top + target_height))


def _png_bytes(image: Image.Image) -> bytes:
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def build_wallet_photo_assets(data: bytes) -> dict[str, bytes]:
    try:
        with Image.open(BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Unsupported image format") from exc

    return {
        "background.png": _png_bytes(_center_crop(image, (180, 220))),
        "background@2x.png": _png_bytes(_center_crop(image, (360, 440))),
        "background@3x.png": _png_bytes(_center_crop(image, (540, 660))),
        "strip.png": _png_bytes(_center_crop(image, (375, 123))),
        "strip@2x.png": _png_bytes(_center_crop(image, (750, 246))),
        "strip@3x.png": _png_bytes(_center_crop(image, (1125, 369))),
        "thumbnail.png": _png_bytes(_center_crop(image, (90, 90))),
        "thumbnail@2x.png": _png_bytes(_center_crop(image, (180, 180))),
        "thumbnail@3x.png": _png_bytes(_center_crop(image, (270, 270))),
    }


def _wrapped_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def build_completed_share_image(datepass: dict, photo_data: bytes | None = None) -> bytes:
    width, height = 1080, 1920
    image = Image.new("RGB", (width, height), "#151820")
    draw = ImageDraw.Draw(image)
    accent = datepass.get("template_accent", "#ffb4a2")
    draw.rectangle((0, 0, width, height), fill="#151820")
    draw.rectangle((0, 0, width, 22), fill=accent)

    if photo_data:
        try:
            with Image.open(BytesIO(photo_data)) as source:
                photo = ImageOps.exif_transpose(source).convert("RGB")
                image.paste(_center_crop(photo, (920, 920)), (80, 140))
        except (UnidentifiedImageError, OSError):
            draw.rounded_rectangle((80, 140, 1000, 1060), radius=44, fill="#262b36")
    else:
        draw.rounded_rectangle((80, 140, 1000, 1060), radius=44, fill="#262b36")

    font = ImageFont.load_default()
    large = ImageFont.load_default(size=72)
    medium = ImageFont.load_default(size=42)
    small = ImageFont.load_default(size=30)

    y = 1140
    draw.text((80, y), "DatePass Completed", fill=accent, font=medium)
    y += 78
    title = datepass.get("completed_title") or datepass.get("title") or "Our Date"
    for line in _wrapped_lines(draw, title, large, 920)[:3]:
        draw.text((80, y), line, fill="#ffffff", font=large)
        y += 86
    y += 18
    meta = f"{datepass.get('creator_name', 'Creator')} + {datepass.get('recipient_name', 'Guest')}"
    draw.text((80, y), meta, fill="#d9dde8", font=medium)
    y += 62
    place = datepass.get("place", "")
    if place:
        draw.text((80, y), place, fill="#aeb6c8", font=small)
        y += 52
    story = datepass.get("completed_message") or datepass.get("message", "")
    for line in _wrapped_lines(draw, story, small, 920)[:5]:
        draw.text((80, y), line, fill="#d9dde8", font=small)
        y += 42

    draw.text((80, 1790), "datepass", fill="#aeb6c8", font=small)
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()
