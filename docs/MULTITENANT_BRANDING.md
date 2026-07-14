# Branding multitenant de DatePASS

Esta es la arquitectura operativa del branding de negocio. Los presets
estáticos de `app/branding/themes/` siguen siendo la base de diseño; cada
tenant guarda únicamente sus decisiones y referencias privadas de assets.

## Modelo persistido

El registro vive en la misma tabla DynamoDB, con una llave determinista que
evita scans y no requiere un GSI nuevo:

```json
{
  "id": "brand-theme#tenant-uuid",
  "kind": "brand_theme",
  "tenant_id": "tenant-uuid",
  "schema_version": 1,
  "version": 3,
  "preset_id": "gym",
  "logo_text": "Studio Norte",
  "colors": {
    "background": "rgb(16, 24, 32)",
    "foreground": "rgb(255, 255, 255)",
    "label": "rgb(255, 179, 71)"
  },
  "assets": {
    "logo.png": "brand-assets/tenant-uuid/tenant/set-id/logo.png"
  },
  "product_overrides": {
    "coupon": {
      "preset_id": "loyalty",
      "logo_text": "Norte Rewards",
      "colors": {},
      "assets": {}
    }
  }
}
```

Las llaves privadas de S3 nunca salen en la API ni se insertan en el HTML. Los
endpoints autenticados y los links públicos protegidos por `share_token`
sirven los bytes cuando un preview los necesita.

## Resolución

Para cada combinación tenant + producto + pase se resuelve, de mayor a menor
prioridad:

1. override puntual del pase (`branding` en `B2BPassCreate`);
2. override del producto dentro del tema del tenant;
3. identidad general del tenant;
4. preset elegido (incluyendo su variante por producto);
5. preset del vertical del producto;
6. preset `base` y assets genéricos.

Cada propiedad cae de forma independiente. Un producto puede reemplazar solo
`logo_text`, por ejemplo, y heredar colores y assets del tenant. Los assets se
resuelven también por archivo: un logo personalizado no obliga a subir icon o
strip.

Al emitir un pase nuevo, el resultado final se guarda en `brand_snapshot`:

```json
{
  "schema_version": 1,
  "preset_id": "loyalty",
  "preset_version": 1,
  "tenant_theme_version": 3,
  "logo_text": "Norte Rewards",
  "colors": { "background": "rgb(...)" },
  "assets": { "logo.png": "brand-assets/..." },
  "sources": { "colors": "product", "assets": "tenant" }
}
```

Esto hace reproducible la regeneración: editar la marca afecta pases futuros,
pero no cambia silenciosamente uno ya emitido. Los objetos de assets son
inmutables y versionados; “Heredar” retira la referencia del tema sin borrar
un objeto que todavía puede usar un snapshot antiguo.

## Validación de colores y assets

- La API acepta `#rrggbb` o `rgb(r, g, b)` y persiste siempre RGB canónico.
- Contraste mínimo: 3:1 para texto principal y 2:1 para etiquetas.
- `logo_text`: máximo 40 caracteres y puede quedar vacío si el wordmark ya
  contiene el nombre.
- Uploads: PNG, JPEG o WebP, un solo frame, máximo 8 MB y 25 megapíxeles.
- El pipeline corrige orientación EXIF, convierte a PNG, recorta/contiene según
  el tipo y genera original, `@2x` y `@3x`.
- `icon` y `thumbnail` usan crop cuadrado; `logo` conserva proporción sobre un
  canvas transparente; `strip` genera variantes store/coupon y event.
- Si un objeto privado no puede leerse, el generador registra el problema y
  usa el asset equivalente del preset. La emisión no se cae por un archivo
  opcional ausente.

Regla PassKit: un `eventTicket` con `strip` no incluye `thumbnail` ni
`background`. Thumbnail queda disponible para `generic` o para un futuro
event ticket deliberadamente configurado sin strip. Apple Watch no muestra
strip, thumbnail ni reverso, por lo que logo, `logoText` y jerarquía de campos
deben funcionar por sí solos.

Referencias oficiales: [Pass Design and Creation](https://developer.apple.com/library/archive/documentation/UserExperience/Conceptual/PassKit_PG/Creating.html) y [Wallet HIG](https://developer.apple.com/design/human-interface-guidelines/wallet).

## API y dashboard

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/api/b2b/branding/presets` | catálogo público de presets |
| `GET` | `/api/my/branding` | tema, productos y presets del tenant autenticado |
| `PUT` | `/api/my/branding` | reemplaza configuración editable con control de versión |
| `POST` | `/api/my/branding/assets/{kind}` | valida, normaliza y guarda un asset |
| `DELETE` | `/api/my/branding/assets/{kind}` | vuelve a heredar el asset |
| `GET` | `/api/my/branding/assets/{filename}` | preview autenticado de un asset resuelto |
| `GET` | `/branding` | panel con scopes, presets, uploads y preview en vivo |

Las escrituras llevan `version`/`expected_version`. DynamoDB aplica una
condición atómica para evitar que una pestaña sobrescriba cambios de otra; un
conflicto devuelve `409`.

La API de creación conserva `colors` por compatibilidad y agrega:

```json
{
  "product_id": "gym_membership",
  "fields": { "member_name": "Ana" },
  "branding": {
    "preset_id": "events",
    "logo_text": "VIP Night",
    "colors": {
      "background": "#111111",
      "foreground": "#ffffff",
      "label": "#d4af77"
    }
  }
}
```

No se aceptan llaves de S3 desde el cliente. Los assets puntuales se configuran
en el scope de producto mediante el panel/upload autenticado.

## Migración desde el sistema anterior

La migración es lazy, idempotente y no destructiva:

1. Un tenant sin `brand_theme` sigue funcionando con el preset de su vertical.
2. En su primera lectura de branding o primera emisión se crea
   `brand-theme#{tenant_id}` mediante escritura condicional.
3. Si `tenant.brand_color` es válido, se canonicaliza como fondo y se eligen
   automáticamente colores legibles para texto/labels.
4. `tenant.logo_url` se marca como pendiente, pero no se descarga: evita SSRF,
   cambios remotos y builds no reproducibles. El dashboard pide subir el archivo.
5. Pases anteriores sin `brand_snapshot` conservan exactamente el builder y
   fallback históricos. Pases nuevos usan snapshot.
6. Después del despliegue se puede medir cuántos tenants conservan
   `legacy_logo_url`; no hace falta pausar el servicio ni reescribir pases.

No se elimina `brand_color`, `logo_url`, `theme_id`, `theme_version` ni `colors`
en esta versión. Son campos de compatibilidad y permiten rollback seguro.

## Ejecución local

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
python -m uvicorn app.main:app --reload
```

Después de crear/iniciar sesión, abre `http://127.0.0.1:8000/branding`.
