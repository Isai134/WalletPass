from __future__ import annotations

"""Safe normalization pipeline for business-uploaded Wallet artwork."""

import io
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

BRAND_ASSET_MAX_BYTES = 8 * 1024 * 1024
BRAND_ASSET_MAX_PIXELS = 25_000_000
BRAND_ASSET_KINDS = ("icon", "logo", "strip", "thumbnail")

ASSET_KIND_FILES: dict[str, tuple[str, ...]] = {
    "icon": ("icon.png", "icon@2x.png", "icon@3x.png"),
    "logo": ("logo.png", "logo@2x.png", "logo@3x.png"),
    "strip": (
        "strip-store.png",
        "strip-store@2x.png",
        "strip-store@3x.png",
        "strip-event.png",
        "strip-event@2x.png",
        "strip-event@3x.png",
    ),
    "thumbnail": ("thumbnail.png", "thumbnail@2x.png", "thumbnail@3x.png"),
}

_OUTPUT_SIZES: dict[str, tuple[int, int]] = {
    "icon.png": (29, 29),
    "icon@2x.png": (58, 58),
    "icon@3x.png": (87, 87),
    "logo.png": (160, 50),
    "logo@2x.png": (320, 100),
    "logo@3x.png": (480, 150),
    "strip-store.png": (375, 144),
    "strip-store@2x.png": (750, 288),
    "strip-store@3x.png": (1125, 432),
    "strip-event.png": (375, 98),
    "strip-event@2x.png": (750, 196),
    "strip-event@3x.png": (1125, 294),
    "thumbnail.png": (90, 90),
    "thumbnail@2x.png": (180, 180),
    "thumbnail@3x.png": (270, 270),
}

_MIN_SOURCE_SIZE = {
    "icon": (58, 58),
    "logo": (160, 50),
    "strip": (750, 196),
    "thumbnail": (180, 180),
}


def _png_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _render(source: Image.Image, kind: str, size: tuple[int, int]) -> Image.Image:
    if kind == "logo":
        canvas = Image.new("RGBA", size, (0, 0, 0, 0))
        contained = ImageOps.contain(source, size, method=Image.Resampling.LANCZOS)
        offset = ((size[0] - contained.width) // 2, (size[1] - contained.height) // 2)
        canvas.alpha_composite(contained, offset)
        return canvas
    return ImageOps.fit(source, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))


def normalize_brand_asset(kind: str, data: bytes, filename: str = "asset") -> dict[str, bytes]:
    """Validate one upload and derive every required @1x/@2x PNG variant."""
    if kind not in BRAND_ASSET_KINDS:
        raise ValueError(f"Unsupported asset kind: {kind}")
    if not data:
        raise ValueError("El archivo está vacío")
    if len(data) > BRAND_ASSET_MAX_BYTES:
        raise ValueError("El asset excede el límite de 8 MB")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if (getattr(probe, "n_frames", 1) or 1) != 1:
                raise ValueError("Los assets animados no son compatibles con Apple Wallet")
            if probe.format not in {"PNG", "JPEG", "WEBP"}:
                raise ValueError("Usa una imagen PNG, JPEG o WebP")
            if probe.width * probe.height > BRAND_ASSET_MAX_PIXELS:
                raise ValueError("La imagen supera el límite de 25 megapíxeles")
            probe.load()
            image = ImageOps.exif_transpose(probe).convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        safe_name = Path(filename or "asset").name
        raise ValueError(f"{safe_name!r} no es una imagen válida") from exc

    minimum = _MIN_SOURCE_SIZE[kind]
    if image.width < minimum[0] or image.height < minimum[1]:
        raise ValueError(
            f"Resolución insuficiente para {kind}: {image.width}x{image.height}; mínimo {minimum[0]}x{minimum[1]}"
        )
    if kind == "strip" and image.width / image.height < 1.8:
        raise ValueError("El strip debe ser una imagen horizontal (relación mínima 1.8:1)")

    return {
        output_name: _png_bytes(_render(image, kind, _OUTPUT_SIZES[output_name]))
        for output_name in ASSET_KIND_FILES[kind]
    }


def asset_kind_for_filename(filename: str) -> str | None:
    return next((kind for kind, names in ASSET_KIND_FILES.items() if filename in names), None)
