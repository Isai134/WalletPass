# Auditoría Apple Wallet — DatePASS

Fecha: 2026-07-13. Estado de la suite al auditar: **123 pruebas, todas pasan** (`python -m pytest -q`, 7.4s).
Todo lo descrito abajo es hecho comprobado leyendo el código, salvo donde se marca explícitamente como *hipótesis*.

---

## 1. Flujo actual: del negocio a la descarga del `.pkpass`

### Flujo B2B (plataforma multi-tenant)

1. **Alta de tenant** — `POST /api/b2b/tenants` (requiere `X-DatePass-Creator-Key`). `app/b2b_routes.py:new_tenant_item` genera `tenant-{uuid4}` y una API key que se devuelve una sola vez; solo se persiste su hash SHA-256 en DynamoDB.
2. **Creación de pase** — `POST /api/b2b/passes` (headers `X-Tenant-Id` + `X-Tenant-Key`). `create_pass_for_tenant`:
   - resuelve el producto en el catálogo (`app/b2b_catalog.py:get_product`, estricto: producto desconocido → 422);
   - valida campos contra el `field_schema` del producto (`app/b2b_pass.py:validate_product_fields`, con topes de longitud por zona);
   - persiste el item (`kind="b2b_pass"`, `share_token`, `colors` opcionales por pase) en DynamoDB;
   - llama `WalletPassService.generate_and_store` → construye, firma y sube el `.pkpass` a S3 (`passes/{id}/{producto}.pkpass`).
3. **Preview** — `GET /b2b/passes/{id}/{share_token}` renderiza HTML aproximado (`app/b2b_preview.py`).
4. **Descarga** — `GET /b2b/passes/{id}/{share_token}/download` → redirect 302 a URL prefirmada de S3 de corta duración. Las rutas legacy (`/pass/{id}`, `/status/{id}`) devuelven 404 para items B2B.
5. **Actualización** — `POST /api/b2b/passes/{id}/update` mergea campos, revalida y regenera/sobrescribe el `.pkpass`. No hay push de Wallet (sin `webServiceURL`); el usuario debe re-descargar.

También existe un flujo SaaS de sesión (`app/saas_routes.py`) que reutiliza `create_pass_for_tenant`, y una galería demo sin AWS (`/b2b/demo`, `app/b2b_demo.py`).

### Flujos legacy (romántico)

- **Invitación**: `POST /api/datepasses` o `POST /invite` → boardingPass firmado en S3.
- **Completed**: subida de 1–3 fotos → `photos.build_wallet_photo_assets` genera assets → eventTicket `datepass-completed.pkpass`.
- **Memories**: `POST /memories` (multipart, foto) → eventTicket conmemorativo.

## 2. Archivos y funciones responsables

| Responsabilidad | Archivo / función |
|---|---|
| Orquestador de generación, ensamblado de assets, manifest, firma, ZIP, S3 | `app/wallet_pass.py` → `WalletPassService.build_pkpass`, `generate_and_store` |
| `pass.json` legacy invitation (boardingPass) | `wallet_pass.py:_build_pass_json` (rama final, hardcodeado) |
| `pass.json` completed / memory (eventTicket) | `wallet_pass.py:_build_completed_pass_json`, `_build_memory_pass_json` (hardcodeados) |
| `pass.json` B2B (puro, sin AWS) | `app/b2b_pass.py:build_b2b_pass_json` |
| Catálogo de productos, esquemas de campos, colores default | `app/b2b_catalog.py` (`PRODUCTS`, `PassStyle`, `ColorScheme`, `LOCATION_VALUE_MAX`) |
| Plantillas románticas legacy (colores + copy) | `app/datepass_templates.py` |
| Tokens de tema **solo para el preview web** | `app/b2b_themes.py` (`PreviewTheme`, keyed por vertical) |
| Preview HTML aproximado B2B | `app/b2b_preview.py:b2b_pass_preview` |
| Validación de fotos y assets de foto @1x/@2x/@3x | `app/photos.py` (`validate_photo`, `build_wallet_photo_assets`) |
| Assets placeholder por vertical | `scripts/generate_vertical_assets.py` (Pillow, offline) |
| Assets binarios | `app/assets/` (genéricos) y `app/assets/verticals/{vertical}/` |
| Secretos Apple (cert, key, WWDR, ids) | `app/config.py:get_wallet_secret` ← Secrets Manager `datepass/apple-wallet` |
| Rutas B2B y auth de tenant | `app/b2b_routes.py` |

## 3. Tipos de pase y estructura de `pass.json`

Estilos PassKit en uso (definidos en `PassStyle`, `app/b2b_catalog.py`):

| Estilo | Productos |
|---|---|
| `boardingPass` | `datepass_invitation` (con `transitType: PKTransitTypeGeneric`) |
| `eventTicket` | `datepass_completed`, `gym_day_pass`, `event_ticket`, memories y completed legacy |
| `storeCard` | `pilates_membership`, `pilates_class_pack`, `gym_membership`, `wellness_package`, `loyalty_card` |
| `coupon` | `coupon` |
| `generic` | definido en el enum pero **sin producto que lo use** |

Estructura común del `pass.json` generado: `formatVersion: 1`, identificadores desde Secrets Manager, `serialNumber` = UUID del item (identidad Wallet = `passTypeIdentifier + serialNumber`), `description`, `logoText` (nombre del tenant), `backgroundColor`/`foregroundColor`/`labelColor` en formato `rgb(r, g, b)`, diccionario de estilo con buckets `headerFields/primaryFields/secondaryFields/auxiliaryFields/backFields` (los vacíos se omiten), `barcodes` (QR, `iso-8859-1`, `altText` = primeros 8 chars del serial), `expirationDate`/`relevantDate` opcionales validados como ISO 8601 con offset. Los campos de fecha reciben `dateStyle/timeStyle` solo si el valor es un datetime ISO real con zona horaria.

## 4. Assets actuales

### Genéricos — `app/assets/`
`icon.png` (29×29), `icon@2x.png` (58×58), `logo.png` (160×50), `logo@2x.png` (320×100). Los 4 son obligatorios en cada bundle: si falta uno se lanza `RuntimeError` (`wallet_pass.py:310`).

### Por vertical — `app/assets/verticals/{vertical}/`
6 verticales (`romantic`, `pilates`, `gym`, `wellness`, `events`, `loyalty`) × 8 PNGs: `icon(.@2x)`, `logo(.@2x)`, `strip-store(.@2x)` 375×144/750×288, `strip-event(.@2x)` 375×98/750×196. Son gradientes placeholder generados por `scripts/generate_vertical_assets.py`; una prueba verifica los tamaños (`test_strip_assets_have_style_specific_sizes`).

### Carga en el bundle (`wallet_pass.py:build_pkpass`)
1. Para `icon/logo`: usa el del vertical del producto si existe, si no cae al genérico.
2. Strips: `_STRIP_SOURCES` mapea estilo → par de archivos fuente (`strip-store` para storeCard/coupon, `strip-event` para eventTicket) y los embebe como `strip.png`/`strip@2x.png`. boardingPass no lleva strip (correcto: Wallet lo ignora).
3. **La foto del usuario gana**: si el item trae `photo_assets` con `strip.*`, el placeholder del vertical se omite.

### Assets de foto — `app/photos.py:build_wallet_photo_assets`
Genera desde la foto subida: `background` 180×220/@2x/@3x, `strip` 375×123/@2x/@3x, `thumbnail` 90×90/@2x/@3x (center-crop Lanczos, PNG optimizado).

### Huecos verificados
- No hay `icon@3x`/`logo@3x` ni `strip@3x` en placeholders (la foto de usuario sí genera @3x).
- No se envían `thumbnail`/`background` para B2B (solo estilos con strip).
- El strip de foto usa 375×123 mientras el placeholder storeCard usa 375×144 (ambos válidos según estilo, pero el pipeline de foto no distingue estilo).
- No hay validación de dimensiones al construir el bundle: se embebe lo que haya en disco.

## 5. Sistema de temas existente y limitaciones

Hoy conviven **cuatro fuentes de verdad visuales, desconectadas entre sí**:

1. `app/datepass_templates.py` — 3 plantillas románticas legacy (colores Wallet + copy origen/destino + accent CSS).
2. `app/b2b_catalog.py` — `default_colors` (ColorScheme) **por producto**, con override de colores **por pase** (`item["colors"]`, se persiste tal cual).
3. `app/b2b_themes.py` — `PreviewTheme` **por vertical**, solo tokens CSS del preview (accent, glow, glyph, tagline). Nunca entra en `pass.json`.
4. `scripts/generate_vertical_assets.py` — `PALETTES` **por vertical**, duplicando a mano los colores del catálogo ("mirrors app/b2b_catalog.py palettes").

Limitaciones concretas:

- **No existe el concepto "tema" como entidad**: los colores viven en el producto, los tokens de preview en el vertical, los assets en carpetas por vertical y las paletas del script en otro diccionario. Agregar un "tema" nuevo exige tocar 3–4 archivos y regenerar assets manualmente → deriva garantizada.
- **No hay branding por tenant**: un tenant no puede subir su logo/icono; todos los negocios del mismo vertical comparten los mismos placeholders. Solo puede cambiar 3 colores por pase.
- **Los colores de tenant no se validan en el builder**: `build_b2b_pass_json` inserta `colors["background"]` sin validar formato `rgb()` (el preview sí valida con `_RGB_PATTERN`; el `pass.json` no). Un valor malformado llega firmado al `pass.json`.
- **Los builders legacy (memory/completed/invitation) tienen colores y layout hardcodeados** dentro de `wallet_pass.py`, incluida la cadena literal `"Franco + {partner_name}"` en memories (`wallet_pass.py:202`).
- Sin `@3x`, sin localización (`.lproj`), sin `stripColor`-like controls (no existen en PassKit — correcto no inventarlos).

## 6. Firma, manifest, certificados y secretos

- **Manifest**: SHA-1 de cada archivo del bundle (requisito de PassKit), JSON ordenado (`build_pkpass`).
- **Firma**: PKCS#7 detached DER con `cryptography` (`_sign_manifest`): certificado de Pass Type ID + clave privada + certificado intermedio WWDR incluido, SHA-256, opciones `DetachedSignature + Binary`. Correcto según el contrato de PassKit.
- **Secretos**: exclusivamente en AWS Secrets Manager (`datepass/apple-wallet`), leídos en runtime por `config.py:get_wallet_secret`, que valida las 7 claves requeridas. Nada en el repo. Las pruebas usan un certificado autofirmado efímero generado en memoria.
- **Separación ya limpia**: `_sign_manifest` depende solo de los bytes del manifest. Un Theme Engine puede cambiar todo lo visual **sin tocar una línea de firma ni de secretos**. Nota: `get_wallet_secret` no cachea (una llamada a Secrets Manager por pase generado) — irrelevante para el rediseño, anotado como deuda menor.

## 7. Preview actual vs. Wallet real

`app/b2b_preview.py` genera una página HTML autocontenida (inline CSS, sin JS externo) con: disclaimer explícito de aproximación, tarjeta con sheen/gradiente, notches para eventTicket/coupon, pseudo-QR determinístico (SVG derivado de SHA-256 del serial, marcado como "QR de ejemplo"), panel de reverso, y CTA de descarga. Valida colores y hace escape HTML.

Diferencias conocidas y honestas frente a Wallet real (varias ya documentadas en README):
- iOS controla tipografía, truncado, espaciado y colocación real de campos; el preview no reproduce el layout exacto por estilo (p. ej. las posiciones de primary en storeCard vs eventTicket difieren en iOS).
- El preview **no muestra los assets reales** (logo/strip PNG del bundle): usa un `brand-mark` con glifo del tema y un div `.strip` con gradiente CSS, no las imágenes que van dentro del `.pkpass`. Es la mayor divergencia actual.
- El QR real solo aparece en Wallet; el preview lo declara.
- El CTA es un botón propio, no el badge oficial "Add to Apple Wallet" (pendiente documentado para producción).

Los flujos legacy tienen sus propios previews en `templates.py`/`saas_ui.py`, no unificados con el B2B.

## 8. Cobertura de pruebas

123 pruebas en 9 archivos, todas pasando:

- `test_b2b_pass_json.py` (18): forma del `pass.json` por producto, fechas ISO vs texto libre, expiración, barcode, topes por zona, bundle ZIP con manifest/firma verificados con certificado efímero, prioridad foto vs placeholder, tamaños de strips.
- `test_b2b_routes.py` (25): auth de tenant, aislamiento entre tenants, share tokens, 422s, previews por producto, demo, rutas legacy no tocan items B2B.
- `test_b2b_catalog.py` (5+): productos requeridos, estilos, lookup estricto, zonas dentro de límites Wallet.
- `test_package_structure.py` (3): assets requeridos, memory eventTicket, fotos en bundle.
- `test_photos.py` (6), `test_datepass_workflow.py` (5), `test_saas_flow.py` (16), `test_create_page.py` (4), `test_admin_memories.py` (7).

**Huecos de cobertura relevantes para el rediseño**: no hay pruebas de resolución de tema (válido/inválido/inexistente), de fallback por asset faltante (el fallback vertical→genérico existe pero no está probado), de validación de colores de tenant en `pass.json`, ni de dimensiones de assets al ensamblar el bundle.

## 9. Deuda técnica y riesgos

### P0 — corregir dentro del rediseño (afectan el producto firmado)
- **Colores de tenant sin validar en `pass.json`** (`b2b_pass.py:101-103`): un override malformado se firma y se envía; Wallet lo ignora o degrada en silencio. El preview y el builder validan distinto → preview y pase pueden divergir.
- **Cuádruple fuente de verdad de paletas** (catálogo / temas de preview / script de assets / plantillas legacy): cualquier ajuste de marca requiere sincronización manual; ya es "mirrors … palettes" por comentario, no por código.

### P1 — deuda estructural que el Theme Engine debe resolver
- Builders legacy (invitation/memory/completed) hardcodeados dentro de `WalletPassService`, con colores literales y el nombre personal `"Franco"` embebido (memories).
- Sin branding por tenant (logo/icon/strip propios); solo 3 colores por pase.
- Selección de assets por condicionales dispersos en `build_pkpass` (`_STRIP_SOURCES`, checks de existencia inline) — justo el patrón que el rediseño quiere eliminar.
- El preview no consume los assets reales del bundle; coherencia visual limitada.
- Pipeline de foto no distingue estilo (strip 375×123 para todo) ni valida contra el estilo destino.

### P2 — menor
- `PassStyle.generic` sin uso; sin `thumbnail`/`background` en B2B; sin `@3x` en placeholders; `logoText` sin tope de longitud; `get_wallet_secret` sin caché; sin localización `.lproj`; falta el badge oficial de Apple en el preview.

### Riesgos del rediseño
- Regressión en pases existentes si cambian los defaults de color/asset de productos ya emitidos (la regeneración en `/update` usa el estado actual del código).
- Cambiar nombres de archivo de assets rompe el manifest solo si se olvida rehashear — el manifest se calcula al vuelo, así que el riesgo real es *enviar* assets con tamaño inválido, que Wallet rechaza silenciosamente o muestra mal.
- No prometer paridad pixel-perfect del preview (restricción del proyecto y de iOS).

## 10. Recomendación de arquitectura (sin implementación aún)

**Objetivo**: un solo concepto `Theme` como fuente de verdad de todo lo visual, resuelto en capas, sin condicionales dispersos.

### 10.1 Theme Engine (`app/themes/`)

```text
app/themes/
  __init__.py          # API pública: resolve_theme(), get_theme(), list_themes()
  engine.py            # carga, validación, caché y resolución en cascada
  spec.py              # ThemeSpec / WalletColors / PreviewTokens / AssetSet (dataclasses frozen)
  library/
    {theme_id}/
      theme.json       # contrato de la diseñadora: colores, tokens preview, metadatos
      icon.png … strip-event@2x.png   # assets del tema (opcionales, con fallback)
```

- `ThemeSpec`: `theme_id`, `display_name`, `vertical`, colores Wallet (`background/foreground/label`, validados `rgb()`), tokens de preview (accent, glow, glyph, tagline), y rutas de assets resueltas.
- **Resolución en cascada** (primera capa que tenga el valor gana):
  `overrides por pase` → `tema del tenant` (`tenant["theme_id"]`, nuevo campo opcional) → `tema default del producto` → `tema default del vertical` → `tema base global`.
- **Fallback de assets por archivo**: asset del tema → asset del vertical → genérico de `app/assets/`. Icono y logo siempre presentes (garantizado por el fallback global); tema inexistente → tema del vertical (nunca excepción en runtime de generación, sí error 422 si un tenant pide explícitamente un tema inválido).
- Validación al cargar: `theme.json` con esquema estricto (claves desconocidas → error), colores `rgb()`, dimensiones de PNG contra la tabla PassKit (falla en carga/CI, no en emisión).

### 10.2 Migración por fases (commits pequeños)

1. **Theme Engine puro + temas actuales portados** (`romantic`, `pilates`, `gym`, `wellness`, `events`, `loyalty` como `theme.json` que reproducen byte a byte los colores actuales). Pruebas de resolución/fallback. Cero cambios de comportamiento.
2. `b2b_catalog.default_colors` y `b2b_themes.get_theme` delegan al engine (estos módulos quedan como fachadas deprecadas). `build_b2b_pass_json` valida colores de override con el mismo validador del engine.
3. `wallet_pass.build_pkpass` consume `AssetSet` del engine en lugar de `_STRIP_SOURCES` + checks inline.
4. `b2b_preview` consume `PreviewTokens` y, donde sea posible, muestra los assets reales del tema (logo/strip como data URI o endpoint estático) para coherencia preview↔Wallet.
5. `scripts/generate_vertical_assets.py` lee las paletas desde `theme.json` (elimina la duplicación).
6. Opcional (aprobación aparte): campo `theme_id` en tenant + assets subidos por tenant en S3.
7. Documentación para diseñadoras: `docs/THEME_AUTHORING.md` (contrato `theme.json`, tabla exacta de tamaños PassKit, qué NO puede controlarse porque lo decide iOS).

### 10.3 Archivos a modificar / crear

| Acción | Archivo |
|---|---|
| Crear | `app/themes/` (engine, spec, library con 6+ temas), `docs/THEME_AUTHORING.md`, `tests/test_theme_engine.py` |
| Modificar | `app/wallet_pass.py` (resolución de assets), `app/b2b_pass.py` (validación de colores), `app/b2b_catalog.py` (delegar colores), `app/b2b_themes.py` (fachada), `app/b2b_preview.py` (tokens + assets reales), `scripts/generate_vertical_assets.py` (leer de temas) |
| Sin tocar | `_sign_manifest`, `config.py`/secretos, certificados, rutas y contratos API públicos, DynamoDB schema (solo campo opcional nuevo en fase 6) |

### 10.4 Pruebas nuevas mínimas

Tema válido resuelve colores/assets correctos; tema inexistente cae al vertical; vertical sin assets cae al genérico; `theme.json` inválido (color malformado, clave desconocida, PNG con tamaño incorrecto) falla en carga; overrides de color inválidos → 422; el bundle firmado de cada producto sigue conteniendo manifest/firma válidos con el engine activo; snapshot de `pass.json` por producto antes/después de la fase 1 (paridad exacta).
