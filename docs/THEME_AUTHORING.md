# Cómo entregar un tema visual para DatePASS (Apple Wallet)

Guía para diseñadoras y diseñadores. Un tema define la identidad visual de los
pases de un vertical o de una marca: colores, assets y tokens del preview web.
No necesitas tocar código Python: un tema es **una carpeta con un `theme.json`
y tus PNGs**.

## Qué controla un tema (y qué no)

Apple Wallet decide la tipografía, el espaciado, el truncado de textos y la
composición final del pase en el iPhone. Un tema **sí** controla:

- los tres colores del pase (`background`, `foreground`, `label`);
- el icono, el logo y las imágenes de strip que van dentro del `.pkpass`;
- los tokens del preview web (acento, glow, glifo, tagline).

Un tema **no** puede controlar: fuentes, tamaños de texto, posiciones de los
campos, bordes, sombras ni animaciones dentro de Wallet. No prometemos paridad
pixel-perfect entre el preview web y el iPhone: es imposible por diseño.

Regla adicional del proyecto: **no se incrusta texto dinámico dentro de las
imágenes** (nombres, fechas, saldos van en campos del pase, nunca "pintados"
en el strip o el logo).

## Estructura de entrega

```text
app/branding/themes/mi-tema/
  theme.json          ← obligatorio
  icon.png            ← opcional (cae al del vertical o al genérico si falta)
  icon@2x.png
  icon@3x.png
  logo.png
  logo@2x.png
  logo@3x.png
  strip-store.png     ← para tarjetas de membresía/lealtad y cupones
  strip-store@2x.png
  strip-store@3x.png
  strip-event.png     ← para boletos de evento
  strip-event@2x.png
  strip-event@3x.png
  thumbnail.png       ← para pases generic
  thumbnail@2x.png
  thumbnail@3x.png
  background.png      ← eventTicket sin strip (opcional)
  background@2x.png
  background@3x.png
```

Todos los PNGs son opcionales: si falta un archivo, el sistema cae en cascada
al asset del vertical, luego al tema base y finalmente al genérico de la
plataforma. Nunca se rompe la generación por un asset faltante.

## `theme.json` — contrato exacto

```json
{
  "theme_id": "mi-tema",
  "version": 1,
  "display_name": "Mi Tema",
  "vertical": "pilates",
  "colors": {
    "background": "rgb(242, 236, 228)",
    "foreground": "rgb(59, 50, 43)",
    "label": "rgb(122, 90, 60)"
  },
  "color_variants": {
    "coupon": {
      "background": "rgb(200, 16, 46)",
      "foreground": "rgb(255, 255, 255)",
      "label": "rgb(255, 214, 165)"
    }
  },
  "preview": {
    "accent": "#b08968",
    "page_glow": "rgba(176, 137, 104, 0.18)",
    "glyph": "◦",
    "tagline": "Tu membresía del estudio, siempre contigo."
  },
  "asset_palette": {
    "start": [242, 236, 228],
    "end": [216, 203, 187],
    "accent": [150, 114, 82]
  }
}
```

Reglas (se validan automáticamente; un tema inválido no carga):

| Campo | Regla |
|---|---|
| `theme_id` | minúsculas/números/guiones, debe coincidir con el nombre de la carpeta |
| `version` | entero ≥ 1; súbelo cuando cambies colores o assets |
| `display_name` | texto no vacío |
| `vertical` | vertical al que aplica por defecto, o `null` |
| `colors.*` | formato `rgb(r, g, b)` exacto, canales 0–255 |
| `color_variants` | opcional; colores alternativos por producto (`coupon`, `datepass_completed`, …) |
| `preview.accent` | color hex `#rrggbb` |
| `preview.page_glow` | `rgba(r, g, b, a)` |
| `preview.glyph` | 1–2 caracteres |
| `preview.tagline` | máx. 90 caracteres |
| `asset_palette` | opcional; solo lo usa el script que genera placeholders |

No se aceptan claves desconocidas (protege contra typos).

## Tamaños exactos de PNG (tabla PassKit)

| Archivo | original | @2x | @3x | Se usa en |
|---|---:|---:|---:|---|
| `icon.png` | 29×29 | 58×58 | 87×87 | todos los pases (y en Mail) |
| `logo.png` | 160×50 | 320×100 | 480×150 | esquina superior izquierda |
| `strip-store.png` | 375×144 | 750×288 | 1125×432 | membresías, lealtad, cupones |
| `strip-event.png` | 375×98 | 750×196 | 1125×294 | boletos de evento |
| `thumbnail.png` | 90×90 | 180×180 | 270×270 | pases genéricos |
| `background.png` | 180×220 | 360×440 | 540×660 | eventTicket sin strip |

Cualquier PNG con nombre desconocido o tamaño incorrecto hace fallar la carga
del tema con un mensaje claro — así el error aparece en desarrollo/CI, nunca
en la emisión de un pase de cliente.

Notas de Wallet a tener en cuenta al diseñar:

- Los strips **no** se muestran en pases estilo boardingPass.
- Un eventTicket con strip no debe llevar `background.png` ni thumbnail
  (regla de Apple aplicada por el adapter).
- Cuando el pase lleva una foto subida por el usuario (DatePass Completed),
  la foto reemplaza al strip del tema.
- `backgroundColor` puede quedar tapado donde se muestra un strip; diseña el
  strip para convivir con el color de fondo.
- El logo se dibuja sobre el color de fondo: entrégalo con transparencia.

## Cómo probar tu tema

Desde la raíz del repositorio, con el entorno activado:

```bash
python -m pytest tests/test_branding_themes.py -q   # valida carga y contratos
python -m uvicorn app.main:app --reload             # previews en /b2b/demo
```

Si el tema es inválido, la suite te dirá exactamente qué campo o archivo
corregir. La revisión visual definitiva se hace agregando un pase real a
Apple Wallet en un iPhone.

## Versionado

Cada preset lleva `theme_id` y `theme_version`. Los pases B2B nuevos guardan
además un `brand_snapshot` ya resuelto; por ello, incrementar el preset no
cambia silenciosamente un pase emitido. Consulta `MULTITENANT_BRANDING.md`
para temas por tenant, overrides, uploads y migración.
