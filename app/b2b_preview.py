from __future__ import annotations

import html
import re

from .b2b_catalog import PassProduct

_RGB_PATTERN = re.compile(r"^rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)$")


def _safe(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _color(candidate: str, fallback: str) -> str:
    return candidate if candidate and _RGB_PATTERN.match(candidate) else fallback


def _field_block(label: str, value: str, css_class: str) -> str:
    return (
        f'<div class="field {css_class}"><span class="label">{_safe(label)}</span>'
        f'<span class="value">{_safe(value)}</span></div>'
    )


def b2b_pass_preview(item: dict, product: PassProduct, pass_url: str) -> str:
    colors = item.get("colors") or {}
    background = _color(colors.get("background", ""), product.default_colors.background)
    foreground = _color(colors.get("foreground", ""), product.default_colors.foreground)
    label_color = _color(colors.get("label", ""), product.default_colors.label)

    fields = item.get("fields", {})
    buckets: dict[str, list[str]] = {"header": [], "primary": [], "secondary": [], "auxiliary": [], "back": []}
    for spec in product.field_schema:
        value = str(fields.get(spec.key, "")).strip()
        if value:
            buckets[spec.location].append(_field_block(spec.label, value, spec.location))
    terms = str(item.get("terms") or product.default_terms).strip()
    if terms and not any(spec.key == "terms" and fields.get("terms") for spec in product.field_schema):
        buckets["back"].append(_field_block("TÉRMINOS", terms, "back"))

    tenant_name = _safe(item.get("tenant_name") or product.display_name)
    serial = _safe(item.get("id", ""))
    barcode = ""
    if product.supports_barcode:
        barcode = (
            '<div class="barcode"><div class="qr" aria-hidden="true"></div>'
            f'<span class="serial">{serial}</span></div>'
        )

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vista previa · {tenant_name}</title>
<style>
  :root {{ color-scheme: light dark; }}
  * {{ box-sizing: border-box; margin: 0; }}
  body {{ font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif; background: #0e0f13; color: #f4f5f7; display: flex; flex-direction: column; align-items: center; padding: 24px 16px 48px; gap: 16px; }}
  .disclaimer {{ max-width: 380px; font-size: 13px; line-height: 1.45; color: #a9adb8; background: #1a1c23; border: 1px solid #2a2d38; border-radius: 12px; padding: 12px 14px; }}
  .card {{ width: 100%; max-width: 380px; border-radius: 14px; padding: 18px 16px 22px; background: {background}; color: {foreground}; box-shadow: 0 12px 30px rgba(0,0,0,.45); }}
  .card-top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-bottom: 14px; }}
  .logo-text {{ font-size: 15px; font-weight: 600; letter-spacing: .04em; }}
  .field {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
  .label {{ font-size: 10px; letter-spacing: .08em; color: {label_color}; text-transform: uppercase; }}
  .value {{ font-size: 15px; overflow-wrap: anywhere; }}
  .primary .value {{ font-size: 24px; font-weight: 600; }}
  .row {{ display: flex; flex-wrap: wrap; gap: 14px 22px; margin-top: 12px; }}
  .barcode {{ margin-top: 18px; background: #fff; color: #111; border-radius: 8px; padding: 12px; display: flex; flex-direction: column; align-items: center; gap: 8px; }}
  .qr {{ width: 96px; height: 96px; background: repeating-conic-gradient(#111 0% 25%, #fff 0% 50%) 0 0/16px 16px; }}
  .serial {{ font-size: 10px; letter-spacing: .04em; word-break: break-all; text-align: center; }}
  .back {{ margin-top: 4px; }}
  .back-panel {{ width: 100%; max-width: 380px; background: #16181f; border: 1px solid #2a2d38; border-radius: 14px; padding: 16px; display: flex; flex-direction: column; gap: 12px; }}
  .back-panel h2 {{ font-size: 12px; letter-spacing: .08em; color: #a9adb8; text-transform: uppercase; }}
  .cta {{ display: inline-block; width: 100%; max-width: 380px; text-align: center; background: #f4f5f7; color: #0e0f13; font-weight: 600; text-decoration: none; padding: 14px 18px; border-radius: 12px; }}
</style>
</head>
<body>
  <div class="disclaimer">⚠️ <strong>Vista previa aproximada.</strong> El diseño final del pase lo controla Apple Wallet en iOS; colores, tipografía y distribución pueden variar en el dispositivo.</div>
  <div class="card">
    <div class="card-top">
      <span class="logo-text">{tenant_name}</span>
      {''.join(buckets['header'])}
    </div>
    {''.join(buckets['primary'])}
    <div class="row">{''.join(buckets['secondary'])}</div>
    <div class="row">{''.join(buckets['auxiliary'])}</div>
    {barcode}
  </div>
  <div class="back-panel">
    <h2>Reverso del pase</h2>
    {''.join(buckets['back'])}
  </div>
  <a class="cta" href="{_safe(pass_url)}">Agregar a Apple Wallet</a>
</body>
</html>"""
