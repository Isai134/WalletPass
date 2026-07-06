from __future__ import annotations

"""Local B2B demo gallery: sample tenants and passes per business product.

Everything here is fixture data rendered in-memory — no repository writes, no
AWS, no signing. The demo preview reuses app.b2b_preview so what a prospect
sees is exactly the real preview design.
"""

import html

from .b2b_catalog import get_product
from .b2b_themes import get_theme

# product_id -> (tenant_name, fields, extras). Values use human-friendly copy
# (free-form dates stay plain text in the real builder too).
DEMO_PASSES: dict[str, dict] = {
    "pilates_membership": {
        "tenant_name": "Alma Pilates Studio",
        "fields": {
            "member_name": "Ana Torres",
            "tier": "Ilimitado",
            "next_class": "Lun · 7:00 am",
            "expires": "31 DIC 2026",
            "member_since": "2025",
            "benefits": "Reformer y mat ilimitados, 2 invitadas al mes y 10% en la boutique del estudio.",
        },
    },
    "pilates_class_pack": {
        "tenant_name": "Alma Pilates Studio",
        "fields": {
            "member_name": "Ana Torres",
            "remaining": "8 de 10",
            "pack_size": "10 clases",
            "next_class": "Mié · 6:30 pm",
            "expires": "30 SEP 2026",
        },
    },
    "gym_membership": {
        "tenant_name": "Ferro Fitness Club",
        "fields": {
            "member_name": "Diego Ramírez",
            "tier": "Black",
            "checkins": "12 este mes",
            "expires": "01 MAR 2027",
            "member_since": "2024",
            "benefits": "Acceso 24/7, todas las sucursales, 1 sesión de coaching al mes.",
        },
    },
    "gym_day_pass": {
        "tenant_name": "Ferro Fitness Club",
        "fields": {
            "member_name": "Sofía Vega",
            "event_date": "Sáb 15 AGO · 9:00 am",
            "venue": "Sucursal Valle",
        },
    },
    "wellness_package": {
        "tenant_name": "Nara Spa & Beauty",
        "fields": {
            "member_name": "Valeria Cantú",
            "remaining": "5",
            "treatment": "Facial premium",
            "next_appointment": "Vie 21 AGO · 4:00 pm",
            "expires": "15 NOV 2026",
            "benefits": "Incluye aromaterapia y bebida de cortesía en cada visita.",
        },
    },
    "event_ticket": {
        "tenant_name": "Luna Nights Events",
        "fields": {
            "event_name": "Noche de Gala 2026",
            "attendee_name": "Ana Torres",
            "event_date": "Sáb 12 SEP · 8:30 pm",
            "zone": "VIP",
            "seat": "A-12",
            "venue": "Teatro de la Ciudad, Monterrey",
        },
    },
    "loyalty_card": {
        "tenant_name": "Café Central",
        "fields": {
            "member_name": "Diego Ramírez",
            "balance": "1,250",
            "tier": "Oro",
        },
    },
    "coupon": {
        "tenant_name": "Café Central",
        "fields": {
            "offer": "2x1 en bebidas",
            "member_name": "Sofía Vega",
            "expires": "31 DIC 2026",
        },
        "barcode_message": "CAFE-2X1-0042",
    },
}


def demo_pass_item(product_id: str) -> dict:
    """Build the in-memory demo pass item for a product (KeyError if not demoed)."""
    fixture = DEMO_PASSES[product_id]
    return {
        "id": f"demo-{product_id.replace('_', '-')}-0001",
        "kind": "b2b_pass",
        "product_id": product_id,
        "tenant_name": fixture["tenant_name"],
        "fields": fixture["fields"],
        "barcode_message": fixture.get("barcode_message", ""),
        "status": "active",
    }


def _safe(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def demo_gallery_page(preview_path: str = "/b2b/demo") -> str:
    cards = []
    for product_id, fixture in DEMO_PASSES.items():
        product = get_product(product_id)
        theme = get_theme(product.vertical)
        colors = product.default_colors
        cards.append(f"""
    <a class="card" href="{_safe(f'{preview_path}/{product_id}')}" style="--bg:{_safe(colors.background)};--fg:{_safe(colors.foreground)};--lb:{_safe(colors.label)};--ac:{_safe(theme.accent)}">
      <span class="chip">{_safe(product.vertical)}</span>
      <span class="mini" aria-hidden="true">
        <span class="mini-brand"><i>{_safe(theme.glyph)}</i>{_safe(fixture['tenant_name'])}</span>
        <b>{_safe(product.display_name)}</b>
      </span>
      <span class="desc">{_safe(product.description)}</span>
      <span class="go">Ver preview →</span>
    </a>""")

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DatePASS · Demo B2B</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; margin: 0; }}
  body {{ font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif; background: #0b0c10; color: #f4f5f7; padding: 24px 16px 48px; display: flex; flex-direction: column; align-items: center; gap: 18px; }}
  header {{ max-width: 760px; text-align: center; display: flex; flex-direction: column; gap: 8px; }}
  h1 {{ font-size: 22px; letter-spacing: .01em; }}
  .sub {{ font-size: 14px; color: #a9adb8; line-height: 1.5; }}
  .note {{ max-width: 760px; font-size: 12.5px; color: #a9adb8; background: rgba(26,28,35,.85); border: 1px solid #2a2d38; border-radius: 12px; padding: 11px 14px; }}
  .grid {{ width: 100%; max-width: 760px; display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 14px; }}
  .card {{ display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 14px; text-decoration: none; color: #e6e8ee; background: #14161c; border: 1px solid #23262f; transition: transform .12s ease, border-color .12s ease; }}
  .card:hover, .card:focus-visible {{ transform: translateY(-2px); border-color: var(--ac); outline: none; }}
  .chip {{ align-self: flex-start; font-size: 10px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: var(--ac); border: 1px solid var(--ac); border-radius: 999px; padding: 3px 9px; }}
  .mini {{ display: flex; flex-direction: column; gap: 6px; border-radius: 10px; padding: 12px; background: linear-gradient(158deg, rgba(255,255,255,.14), rgba(0,0,0,.16)), var(--bg); color: var(--fg); min-height: 84px; }}
  .mini-brand {{ display: flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 650; letter-spacing: .05em; color: var(--lb); text-transform: uppercase; }}
  .mini-brand i {{ font-style: normal; display: grid; place-items: center; width: 18px; height: 18px; border-radius: 6px; background: var(--ac); color: #0b0c10; font-size: 11px; }}
  .mini b {{ font-size: 16px; line-height: 1.25; }}
  .desc {{ font-size: 12.5px; color: #a9adb8; line-height: 1.45; flex: 1; }}
  .go {{ font-size: 13px; font-weight: 650; color: var(--ac); }}
  footer {{ font-size: 11px; color: #6b7078; letter-spacing: .04em; }}
</style>
</head>
<body>
  <header>
    <h1>Galería demo · Wallet passes B2B</h1>
    <p class="sub">Explora los productos por vertical con datos de ejemplo. Cada preview usa el diseño real que verán tus clientes antes de agregar el pase a Apple Wallet.</p>
  </header>
  <p class="note" role="note"><span aria-hidden="true">⚠️</span> <strong>Modo demo.</strong> Datos ficticios, sin descargas reales. Las vistas son aproximaciones: el diseño final lo define Apple Wallet en el iPhone.</p>
  <div class="grid">{''.join(cards)}
  </div>
  <footer>DatePASS · Pases digitales para tu negocio</footer>
</body>
</html>"""
