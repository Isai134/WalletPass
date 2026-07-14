from __future__ import annotations

import hashlib
import html
import re

from .b2b_catalog import PassProduct
from .branding import resolve_theme

_RGB_PATTERN = re.compile(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)")

_PAGE_BG = "#0b0c10"

_STYLE_NAMES_ES = {
    "boardingPass": "Pase de abordar",
    "eventTicket": "Boleto de evento",
    "storeCard": "Tarjeta de membresía",
    "coupon": "Cupón",
    "generic": "Genérico",
}

_STRIP_STYLES = {"storeCard", "coupon", "eventTicket"}


def _safe(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _color(candidate: str, fallback: str) -> str:
    match = _RGB_PATTERN.fullmatch(candidate.strip()) if candidate else None
    if match and all(0 <= int(channel) <= 255 for channel in match.groups()):
        return candidate.strip()
    return fallback


def _rgb_channels(color: str) -> tuple[int, int, int]:
    match = _RGB_PATTERN.fullmatch(color)
    if not match:
        return (0, 0, 0)
    return tuple(int(channel) for channel in match.groups())  # type: ignore[return-value]


def _is_light(color: str) -> bool:
    r, g, b = _rgb_channels(color)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) > 150


def _pseudo_qr(serial: str, size: int = 88) -> str:
    """Deterministic QR-looking SVG: finder squares + hash-seeded modules.

    Decorative only (aria-hidden); the preview labels it as a sample.
    """
    grid = 21
    cell = size / grid
    digest = hashlib.sha256(serial.encode("utf-8")).digest() * 6
    bits = [(byte >> shift) & 1 for byte in digest for shift in range(8)]
    rects = []
    index = 0
    for row in range(grid):
        for col in range(grid):
            in_finder = (row < 7 and col < 7) or (row < 7 and col >= grid - 7) or (row >= grid - 7 and col < 7)
            if in_finder:
                continue
            if bits[index % len(bits)]:
                rects.append(f'<rect x="{col * cell:.1f}" y="{row * cell:.1f}" width="{cell:.1f}" height="{cell:.1f}"/>')
            index += 1

    def finder(x: float, y: float) -> str:
        outer = cell * 7
        mid = cell * 5
        inner = cell * 3
        return (
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{outer:.1f}" height="{outer:.1f}"/>'
            f'<rect x="{x + cell:.1f}" y="{y + cell:.1f}" width="{mid:.1f}" height="{mid:.1f}" fill="#fff"/>'
            f'<rect x="{x + 2 * cell:.1f}" y="{y + 2 * cell:.1f}" width="{inner:.1f}" height="{inner:.1f}"/>'
        )

    finders = finder(0, 0) + finder((grid - 7) * cell, 0) + finder(0, (grid - 7) * cell)
    return (
        f'<svg class="qr" viewBox="0 0 {size} {size}" width="{size}" height="{size}" '
        f'aria-hidden="true" fill="#111">{finders}{"".join(rects)}</svg>'
    )


def _field_block(label: str, value: str, css_class: str, lang: str | None = None) -> str:
    lang_attr = f' lang="{lang}"' if lang else ""
    return (
        f'<div class="field {css_class}"><span class="label"{lang_attr}>{_safe(label)}</span>'
        f'<span class="value"{lang_attr}>{_safe(value)}</span></div>'
    )


def _row(blocks: list[str]) -> str:
    return f'<div class="row">{"".join(blocks)}</div>' if blocks else ""


def b2b_pass_preview(
    item: dict,
    product: PassProduct,
    pass_url: str = "",
    demo: bool = False,
    asset_base_url: str = "",
) -> str:
    snapshot = item.get("brand_snapshot") if isinstance(item.get("brand_snapshot"), dict) else {}
    theme = resolve_theme(theme_id=snapshot.get("preset_id") or item.get("theme_id"), vertical=product.vertical)
    preview = theme.preview
    colors = snapshot.get("colors") or item.get("colors") or {}
    background = _color(colors.get("background", ""), product.default_colors.background)
    foreground = _color(colors.get("foreground", ""), product.default_colors.foreground)
    label_color = _color(colors.get("label", ""), product.default_colors.label)
    light_card = _is_light(background)
    sheen_top = "rgba(255, 255, 255, 0.16)" if not light_card else "rgba(255, 255, 255, 0.30)"
    sheen_bottom = "rgba(0, 0, 0, 0.22)" if not light_card else "rgba(0, 0, 0, 0.06)"
    divider = "rgba(255, 255, 255, 0.14)" if not light_card else "rgba(0, 0, 0, 0.10)"
    tear_color = "rgba(0, 0, 0, 0.25)" if light_card else "rgba(255, 255, 255, 0.35)"

    # romantic products keep legacy English copy on an es page
    content_lang = "en" if product.vertical == "romantic" else None

    fields = item.get("fields", {})
    buckets: dict[str, list[str]] = {"header": [], "primary": [], "secondary": [], "auxiliary": [], "back": []}
    for spec in product.field_schema:
        value = str(fields.get(spec.key, "")).strip()
        if value:
            buckets[spec.location].append(_field_block(spec.label, value, spec.location, lang=content_lang))
    terms = str(item.get("terms") or product.default_terms).strip()
    if terms and not fields.get("terms"):
        buckets["back"].append(_field_block("TÉRMINOS", terms, "back", lang=content_lang))

    tenant_name = _safe(item.get("tenant_name") or product.display_name)
    logo_text = _safe(snapshot.get("logo_text") if "logo_text" in snapshot else item.get("tenant_name") or product.display_name)
    serial = str(item.get("id", ""))
    serial_short = _safe(f"···{serial[-6:]}" if len(serial) > 6 else serial)
    style_value = product.pass_style.value
    style_name = _safe(_STYLE_NAMES_ES.get(style_value, style_value))

    notch_html = '<span class="notch notch-left" aria-hidden="true"></span><span class="notch notch-right" aria-hidden="true"></span>'

    barcode = ""
    if product.supports_barcode:
        tear = ' barcode-tear' if style_value == "coupon" else ""
        coupon_notches = notch_html if style_value == "coupon" else ""
        barcode = (
            f'<div class="barcode{tear}">{coupon_notches}{_pseudo_qr(serial)}'
            '<span class="qr-note">QR de ejemplo — el código real aparece en Apple Wallet</span>'
            f'<span class="serial">{serial_short}</span></div>'
        )

    primary_zone = "".join(buckets["primary"])
    strip_art = ""
    if asset_base_url and style_value in _STRIP_STYLES:
        strip_filename = "strip-event@2x.png" if style_value == "eventTicket" else "strip-store@2x.png"
        strip_art = f'<img class="strip-art" src="{_safe(asset_base_url)}/{strip_filename}" alt="" />'
    if style_value in _STRIP_STYLES and primary_zone:
        strip_notches = notch_html if style_value == "eventTicket" else ""
        primary_zone = f'<div class="strip">{strip_art}{strip_notches}<div class="strip-content">{primary_zone}</div></div>'

    logo_asset = (
        f'<img class="brand-image" src="{_safe(asset_base_url)}/logo@2x.png" alt="" />' if asset_base_url else ""
    )
    thumbnail_asset = (
        f'<img class="thumbnail" src="{_safe(asset_base_url)}/thumbnail@2x.png" alt="" />'
        if asset_base_url and style_value == "generic"
        else ""
    )

    back_items = "".join(f'<li>{block}</li>' for block in buckets["back"])

    if demo:
        cta = (
            '<div class="cta cta-demo" aria-disabled="true">Agregar a Apple Wallet</div>'
            '<p class="cta-note">Modo demo: la descarga se activa al emitir un pase real.</p>'
            '<a class="back-link" href="/b2b/demo">← Volver a la galería demo</a>'
        )
    else:
        cta = (
            f'<a class="cta" href="{_safe(pass_url)}">Agregar a Apple Wallet</a>'
            '<p class="cta-note">Ábrelo desde tu iPhone para agregarlo a Apple Wallet.</p>'
        )

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vista previa · {tenant_name}</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; margin: 0; }}
  body {{
    font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif;
    background: radial-gradient(circle at 50% 18%, {preview.page_glow}, transparent 55%), {_PAGE_BG};
    color: #f4f5f7; display: flex; flex-direction: column; align-items: center;
    padding: 20px 16px 48px; gap: 16px; min-height: 100vh;
  }}
  .disclaimer {{ max-width: 380px; font-size: 12.5px; line-height: 1.45; color: #a9adb8; background: rgba(26, 28, 35, .85); border: 1px solid #2a2d38; border-radius: 12px; padding: 11px 14px; }}
  .stage {{ position: relative; width: 100%; max-width: 380px; }}
  .card {{
    position: relative; width: 100%; border-radius: 12px; padding: 16px 16px 20px;
    background: linear-gradient(158deg, {sheen_top} 0%, rgba(255,255,255,0) 36%, {sheen_bottom} 100%), {background};
    color: {foreground}; box-shadow: 0 18px 44px rgba(0,0,0,.5), 0 2px 8px rgba(0,0,0,.35);
    overflow: hidden;
  }}
  .notch {{ position: absolute; width: 22px; height: 22px; border-radius: 50%; background: {_PAGE_BG}; box-shadow: inset 0 1px 2px rgba(255,255,255,.07); z-index: 2; }}
  .strip .notch {{ top: 50%; transform: translateY(-50%); }}
  .strip .notch-left {{ left: -11px; }}
  .strip .notch-right {{ right: -11px; }}
  .barcode-tear .notch {{ top: -24px; }}
  .barcode-tear .notch-left {{ left: -27px; }}
  .barcode-tear .notch-right {{ right: -27px; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; }}
  .brand {{ display: flex; align-items: center; gap: 8px; min-width: 0; }}
  .brand-mark {{ flex: none; width: 26px; height: 26px; border-radius: 8px; background: {preview.accent}; color: {_PAGE_BG}; display: grid; place-items: center; font-size: 14px; }}
  .brand-image {{ width: auto; max-width: 92px; height: 30px; object-fit: contain; flex: none; }}
  .logo-text {{ font-size: 15px; font-weight: 650; letter-spacing: .03em; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .field {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
  .label {{ font-size: 10px; font-weight: 600; letter-spacing: .09em; color: {label_color}; text-transform: uppercase; }}
  .value {{ font-size: 15px; overflow-wrap: anywhere; }}
  .header {{ text-align: right; }}
  .header .value {{ font-size: 17px; font-weight: 700; }}
  .primary .value {{ font-size: 25px; font-weight: 650; letter-spacing: .01em; }}
  .strip {{ position: relative; margin: 0 -16px 4px; min-height: 92px; padding: 12px 16px 14px; background: linear-gradient(105deg, transparent 55%, {preview.page_glow} 78%, transparent 96%), linear-gradient(rgba(127,127,127,.10), rgba(127,127,127,.10)); border-top: 1px solid {divider}; border-bottom: 1px solid {divider}; overflow: hidden; }}
  .strip-art {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: .72; }}
  .strip-content {{ position: relative; z-index: 1; text-shadow: 0 1px 12px rgba(0,0,0,.28); }}
  .thumbnail {{ float: right; position: relative; z-index: 1; width: 58px; height: 58px; object-fit: cover; border-radius: 9px; margin: 0 0 8px 12px; }}
  .row {{ display: flex; flex-wrap: wrap; gap: 12px 22px; margin-top: 12px; }}
  .barcode {{ margin-top: 18px; background: #fff; color: #111; border-radius: 8px; border: 1px solid rgba(0,0,0,.08); padding: 10px 12px 8px; display: flex; flex-direction: column; align-items: center; gap: 6px; }}
  .barcode-tear {{ position: relative; margin-top: 26px; }}
  .barcode-tear::before {{ content: ""; position: absolute; top: -13px; left: -28px; right: -28px; border-top: 2px dashed {tear_color}; }}
  .qr {{ border-radius: 4px; background: #fff; }}
  .qr-note {{ font-size: 11px; color: #555; text-align: center; }}
  .serial {{ font-size: 10px; letter-spacing: .06em; color: #666; }}
  .tagline {{ max-width: 380px; text-align: center; font-size: 13px; color: #c8ccd6; }}
  .back-panel {{ width: 100%; max-width: 380px; background: rgba(22, 24, 31, .9); border: 1px solid #2a2d38; border-radius: 14px; padding: 16px; }}
  .back-panel h2 {{ font-size: 11px; letter-spacing: .1em; color: #a9adb8; text-transform: uppercase; margin-bottom: 4px; }}
  .back-panel ul {{ list-style: none; padding: 0; }}
  .back-panel li {{ padding: 10px 0; border-bottom: 1px solid #23262f; }}
  .back-panel li:last-child {{ border-bottom: none; }}
  .back-panel .label {{ color: {preview.accent}; }}
  .back-panel .value {{ font-size: 14px; color: #e6e8ee; line-height: 1.45; }}
  .cta {{ display: inline-block; width: 100%; max-width: 380px; text-align: center; background: #101114; color: #f4f5f7; border: 1px solid #2e323c; font-weight: 650; text-decoration: none; padding: 14px 18px; border-radius: 12px; box-shadow: 0 0 0 1.5px {preview.accent}44; }}
  .cta:active {{ transform: scale(.99); }}
  .cta:focus-visible {{ outline: 2px solid {preview.accent}; outline-offset: 2px; }}
  .cta-demo {{ opacity: .55; cursor: default; }}
  .back-link {{ font-size: 13px; color: {preview.accent}; text-decoration: none; }}
  .back-link:focus-visible {{ outline: 2px solid {preview.accent}; outline-offset: 2px; }}
  .cta-note {{ max-width: 380px; font-size: 12px; color: #a9adb8; text-align: center; }}
  .footer {{ font-size: 11px; color: #6b7078; letter-spacing: .04em; }}
</style>
</head>
<body>
  <p class="disclaimer" role="note"><span aria-hidden="true">⚠️</span> <strong>Vista previa aproximada.</strong> El diseño final lo define Apple Wallet en el iPhone; los colores y la distribución pueden variar. Estilo del pase: {style_name}.</p>
  <div class="stage">
    <div class="card style-{style_value}">
      <div class="card-top">
        <div class="brand"><span class="brand-mark" aria-hidden="true">{_safe(preview.glyph)}</span>{logo_asset}<h1 class="logo-text" title="{logo_text}">{logo_text}</h1></div>
        {''.join(buckets['header'])}
      </div>
      {thumbnail_asset}{primary_zone}
      {_row(buckets['secondary'])}
      {_row(buckets['auxiliary'])}
      {barcode}
    </div>
  </div>
  <p class="tagline">{_safe(preview.tagline)}</p>
  <div class="back-panel">
    <h2>Detalles del reverso</h2>
    <ul>{back_items}</ul>
  </div>
  {cta}
  <p class="footer">DatePASS · Pases digitales para tu negocio</p>
</body>
</html>"""
