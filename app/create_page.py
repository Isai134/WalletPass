from __future__ import annotations

"""Unified /create page on the Soft UI system, wired to the real APIs.

Two variants share one template:
- Logged-in business owners ("saas" mode): business products post to the
  session-authenticated POST /api/my/passes — no tenant credentials ever
  appear in the UI.
- Public visitors ("public" mode): the romantic DatePass keeps its original
  free flow (POST /api/datepasses); business card types show a login/signup
  CTA, with the header-authenticated POST /api/b2b/passes kept only as a
  collapsed advanced "integration mode" for API tenants.

Forms are rendered client-side from the catalog field schema embedded here;
sample values from the demo fixtures appear only as input placeholders.
"""

import html
import json

from .b2b_demo import DEMO_PASSES
from .b2b_themes import get_theme
from .saas_ui import BASE_CSS, page_shell

_STYLE_NAMES_ES = {
    "boardingPass": "Pase de abordar",
    "eventTicket": "Boleto de evento",
    "storeCard": "Tarjeta de membresía",
    "coupon": "Cupón",
    "generic": "Genérico",
}


def _safe(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


_EXTRA_CSS = """
.types { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 14px; }
.type-card { position: relative; display: grid; gap: 6px; border-radius: var(--radius-md); padding: 15px; background: var(--surface); box-shadow: var(--shadow-soft); cursor: pointer; transition: var(--transition); }
.type-card:hover { box-shadow: var(--shadow-hover); transform: translateY(-2px); }
.type-card input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.type-card:has(input:checked) { box-shadow: var(--shadow-inset), 0 0 0 3px color-mix(in srgb, var(--accent) 45%, transparent); transform: none; }
.type-card:has(input:focus-visible) { outline: 3px solid var(--primary-soft); }
.type-chip { display: inline-flex; width: max-content; font-size: 10px; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; color: var(--accent); border: 1.5px solid var(--accent); border-radius: 999px; padding: 3px 9px; background: var(--surface-raised); }
.type-name { font-weight: 900; font-size: 14.5px; line-height: 1.3; }
.type-style { color: var(--muted); font-size: 12.5px; }
.templates { display: grid; gap: 12px; }
.template-card { position: relative; display: grid; gap: 4px; border-radius: var(--radius-md); padding: 15px; background: var(--surface); box-shadow: var(--shadow-soft); cursor: pointer; transition: var(--transition); }
.template-card:has(input:checked) { box-shadow: var(--shadow-inset), 0 0 0 3px color-mix(in srgb, var(--accent) 45%, transparent); }
.template-card input[type="radio"] { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.template-name { font-weight: 900; }
.template-mood { color: var(--muted); font-size: 13px; line-height: 1.4; }
.plans { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.plan { position: relative; display: grid; gap: 4px; border-radius: var(--radius-md); padding: 14px; background: var(--surface); box-shadow: var(--shadow-soft); cursor: pointer; transition: var(--transition); }
.plan input { position: absolute; opacity: 0; }
.plan:has(input:checked) { box-shadow: var(--shadow-inset), 0 0 0 3px var(--primary-soft); }
.plan strong { font-size: 14px; }
.plan span { color: var(--muted); font-size: 12.5px; }
details.integration { margin-top: 16px; border-radius: var(--radius-md); background: var(--surface-raised); box-shadow: var(--shadow-inset); padding: 14px 16px; }
details.integration summary { cursor: pointer; font-weight: 800; font-size: 13.5px; color: var(--muted); }
.cta-panel { text-align: center; padding: 28px 20px; }
.cta-panel h2 { margin-bottom: 8px; }
@media (max-width: 480px) { .types { grid-template-columns: 1fr 1fr; } .plans { grid-template-columns: 1fr; } }
"""

_JS = """
const productById = Object.fromEntries(data.products.map((p) => [p.product_id, p]));
const isSaas = data.mode === "saas";
const panelDate = document.getElementById("panel-datepass");
const panelB2b = document.getElementById("panel-b2b");
const panelCta = document.getElementById("panel-cta");
const b2bForm = document.getElementById("b2b-form");
const b2bTitle = document.getElementById("b2b-title");
const b2bDesc = document.getElementById("b2b-desc");
const fieldsBox = document.getElementById("b2b-fields");
const extrasBox = document.getElementById("b2b-extras");
const b2bSubmit = document.getElementById("b2b-submit");
const b2bStatus = document.getElementById("b2b-status");
const successBox = document.getElementById("b2b-success");
let currentProduct = null;

const tenantIdInput = document.getElementById("tenant-id");
const tenantKeyInput = document.getElementById("tenant-key");
if (tenantIdInput) {
  tenantIdInput.value = localStorage.getItem("datepass.tenantId") || "";
  tenantKeyInput.value = localStorage.getItem("datepass.tenantKey") || "";
}

function el(tag, attrs = {}, text = "") {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === false || value === null || value === undefined) continue;
    node.setAttribute(key, value === true ? "" : value);
  }
  if (text) node.textContent = text;
  return node;
}

function fieldControl(spec, placeholder) {
  const wrap = el("div", { class: "field" });
  const id = "b2b-f-" + spec.key;
  wrap.appendChild(el("label", { for: id }, spec.label + (spec.required ? "" : " · opcional")));
  const tag = spec.max_length > 120 ? "textarea" : "input";
  const input = el(tag, {
    id, name: spec.key, maxlength: spec.max_length,
    required: spec.required, placeholder: placeholder || "",
  });
  if (tag === "input") input.setAttribute("type", "text");
  wrap.appendChild(input);
  return wrap;
}

function extraControl(name, label, type, attrs = {}) {
  const wrap = el("div", { class: "field" });
  const id = "b2b-x-" + name;
  wrap.appendChild(el("label", { for: id }, label));
  const tag = type === "textarea" ? "textarea" : "input";
  const input = el(tag, { id, name, ...attrs });
  if (tag === "input") input.setAttribute("type", type);
  wrap.appendChild(input);
  return wrap;
}

function renderProduct(product) {
  currentProduct = product;
  b2bTitle.textContent = product.display_name;
  b2bDesc.textContent = product.description;
  const examples = data.examples[product.product_id] || {};
  fieldsBox.replaceChildren(...product.fields.map((spec) => fieldControl(spec, examples[spec.key])));
  const extras = [];
  if (product.supports_expiration) {
    extras.push(extraControl("expiration_date", "Expira · opcional", "datetime-local"));
  }
  if (product.pass_style === "eventTicket") {
    extras.push(extraControl("relevant_date", "Fecha relevante (aviso en iPhone) · opcional", "datetime-local"));
  }
  if (product.supports_barcode) {
    extras.push(extraControl("barcode_message", "Mensaje del código QR · opcional", "text",
      { maxlength: 300, placeholder: "Si lo dejas vacío se usa el ID del pase" }));
  }
  const terms = extraControl("terms", "Términos (reverso del pase)", "textarea", { maxlength: 1000 });
  terms.querySelector("textarea").value = product.default_terms || "";
  extras.push(terms);
  extrasBox.replaceChildren(...extras);
  successBox.hidden = true;
  b2bForm.hidden = false;
  setB2bStatus("");
}

function selectType(value) {
  const isLegacy = value === "datepass_legacy";
  panelDate.hidden = !isLegacy;
  if (isLegacy) {
    panelB2b.hidden = true;
    if (panelCta) panelCta.hidden = true;
    return;
  }
  if (!isSaas && panelCta) {
    panelCta.hidden = false;
  }
  panelB2b.hidden = false;
  renderProduct(productById[value]);
}
document.querySelectorAll('input[name="card_type"]').forEach((tile) => {
  tile.addEventListener("change", () => selectType(tile.value));
});

function setB2bStatus(text, isError = false) {
  b2bStatus.textContent = text;
  b2bStatus.className = isError ? "status error" : "status";
}

function toWalletDate(value) {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "";
  const pad = (n) => String(Math.abs(n)).padStart(2, "0");
  const offset = -parsed.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  return parsed.getFullYear() + "-" + pad(parsed.getMonth() + 1) + "-" + pad(parsed.getDate()) +
    "T" + pad(parsed.getHours()) + ":" + pad(parsed.getMinutes()) + ":00" +
    sign + pad(Math.floor(Math.abs(offset) / 60)) + ":" + pad(Math.abs(offset) % 60);
}

function describeError(payload, status) {
  const detail = payload && payload.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((entry) => ((entry.loc || []).slice(1).join(".") || "payload") + ": " + entry.msg).join(" · ");
  }
  if (status === 401) return isSaas ? "Tu sesión expiró. Vuelve a iniciar sesión." : "Credenciales de negocio inválidas.";
  return "No se pudo crear el pase (HTTP " + status + ").";
}

b2bForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const headers = { "Content-Type": "application/json" };
  let endpoint = "/api/my/passes";
  if (!isSaas) {
    endpoint = "/api/b2b/passes";
    const tenantId = tenantIdInput.value.trim();
    const tenantKey = tenantKeyInput.value.trim();
    if (!tenantId || !tenantKey) {
      setB2bStatus("Modo integración: captura el Tenant ID y la API key, o inicia sesión con tu cuenta.", true);
      return;
    }
    localStorage.setItem("datepass.tenantId", tenantId);
    localStorage.setItem("datepass.tenantKey", tenantKey);
    headers["X-Tenant-Id"] = tenantId;
    headers["X-Tenant-Key"] = tenantKey;
  }
  const formData = new FormData(b2bForm);
  const fields = {};
  for (const spec of currentProduct.fields) {
    const value = String(formData.get(spec.key) || "").trim();
    if (value) fields[spec.key] = value;
  }
  const body = { product_id: currentProduct.product_id, fields };
  const terms = String(formData.get("terms") || "").trim();
  if (terms) body.terms = terms;
  const barcode = String(formData.get("barcode_message") || "").trim();
  if (barcode) body.barcode_message = barcode;
  const expiration = toWalletDate(formData.get("expiration_date"));
  if (expiration) body.expiration_date = expiration;
  const relevant = toWalletDate(formData.get("relevant_date"));
  if (relevant) body.relevant_date = relevant;

  b2bSubmit.disabled = true;
  setB2bStatus("Creando pase...");
  try {
    const response = await fetch(endpoint, { method: "POST", headers, body: JSON.stringify(body) });
    let payload = {};
    try { payload = await response.json(); } catch (parseError) { payload = {}; }
    if (!response.ok) throw new Error(describeError(payload, response.status));
    document.getElementById("success-id").textContent = payload.id;
    document.getElementById("link-wallet").href = payload.pass_url;
    document.getElementById("link-preview").href = payload.preview_url;
    successBox.dataset.previewUrl = payload.preview_url;
    b2bForm.hidden = true;
    successBox.hidden = false;
    setB2bStatus("");
  } catch (error) {
    setB2bStatus(error.message, true);
  } finally {
    b2bSubmit.disabled = false;
  }
});

document.getElementById("copy-preview").addEventListener("click", async () => {
  await navigator.clipboard.writeText(successBox.dataset.previewUrl || "");
  document.getElementById("copy-preview").textContent = "Link copiado";
});
document.getElementById("create-another").addEventListener("click", () => renderProduct(currentProduct));

const dateForm = document.getElementById("datepass-form");
const dateSubmit = document.getElementById("datepass-submit");
const dateStatus = document.getElementById("datepass-status");
function setDateStatus(text, isError = false) {
  dateStatus.textContent = text;
  dateStatus.className = isError ? "status error" : "status";
}
dateForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  dateSubmit.disabled = true;
  setDateStatus("Creando...");
  try {
    const response = await fetch("/api/datepasses", { method: "POST", body: new FormData(dateForm) });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "No se pudo crear");
    window.location.assign(payload.manage_url);
  } catch (error) {
    setDateStatus(error.message, true);
    dateSubmit.disabled = false;
  }
});
"""


def _type_tiles(products: list[dict]) -> str:
    # the romantic DatePass tile stays available in both modes
    tiles = ["""
        <label class="type-card" style="--accent:#e0806e">
          <input type="radio" name="card_type" value="datepass_legacy" checked />
          <span class="type-chip">romantic</span>
          <span class="type-name">DatePass · Invitación</span>
          <span class="type-style">Flujo original con link para responder</span>
        </label>"""]
    for product in products:
        theme = get_theme(product["vertical"])
        style_name = _STYLE_NAMES_ES.get(product["pass_style"], product["pass_style"])
        tiles.append(f"""
        <label class="type-card" style="--accent:{_safe(theme.accent)}">
          <input type="radio" name="card_type" value="{_safe(product['product_id'])}" />
          <span class="type-chip">{_safe(product['vertical'])}</span>
          <span class="type-name">{_safe(product['display_name'])}</span>
          <span class="type-style">{_safe(style_name)}</span>
        </label>""")
    return "".join(tiles)


def _datepass_panel(datepass_templates: list[dict[str, str]]) -> str:
    template_cards = "\n".join(
        f"""
        <label class="template-card" style="--accent:{_safe(template['accent'])}">
          <input type="radio" name="template_id" value="{_safe(template['id'])}" {"checked" if index == 0 else ""} />
          <span class="template-name">{_safe(template['name'])}</span>
          <span class="template-mood">{_safe(template['mood'])}</span>
        </label>
        """
        for index, template in enumerate(datepass_templates)
    )
    return f"""
  <div id="panel-datepass">
    <form id="datepass-form">
      <section class="card">
        <h2>Plantilla</h2>
        <div class="templates">{template_cards}</div>
      </section>
      <div class="spacer"></div>
      <section class="card">
        <h2>Detalles</h2>
        <div class="split">
          <div class="field"><label for="creator-name">Tu nombre</label><input id="creator-name" name="creator_name" maxlength="80" placeholder="Ej. Franco" autocomplete="name" required /></div>
          <div class="field"><label for="recipient-name">Su nombre</label><input id="recipient-name" name="recipient_name" maxlength="80" placeholder="Ej. Coco" autocomplete="off" required /></div>
        </div>
        <div class="field"><label for="creator-contact">Contacto para avisos</label><input id="creator-contact" name="creator_contact" maxlength="120" placeholder="email o telefono" inputmode="email" /></div>
        <div class="field"><label for="date">Fecha y hora</label><input id="date" name="date" type="datetime-local" required /></div>
        <div class="field"><label for="place">Lugar</label><input id="place" name="place" maxlength="140" placeholder="Ej. Nolitas" required /></div>
        <div class="field"><label for="message">Mensaje</label><textarea id="message" name="message" maxlength="600" placeholder="Escribe la invitacion..." required></textarea></div>
      </section>
      <div class="spacer"></div>
      <section class="card">
        <h2>Versión</h2>
        <div class="plans">
          <label class="plan"><input type="radio" name="plan" value="free" checked /><strong>Gratis</strong><span>Link y estado</span></label>
          <label class="plan"><input type="radio" name="plan" value="paid" /><strong>Paid demo</strong><span>Activa pago demo</span></label>
        </div>
      </section>
      <div class="actions"><button class="btn" id="datepass-submit" type="submit">Crear DatePass</button></div>
      <div id="datepass-status" class="status"></div>
    </form>
  </div>"""


def _cta_panel() -> str:
    return """
  <div id="panel-cta" hidden>
    <section class="card cta-panel">
      <h2>Este pase es para negocios</h2>
      <p class="lead" style="margin:0 auto 16px">Crea una cuenta gratis para generar pases de Apple Wallet con tu marca, sin credenciales técnicas.</p>
      <div class="actions" style="max-width:360px;margin:0 auto">
        <a class="btn" href="/signup">Crear cuenta de negocio</a>
        <a class="btn ghost" href="/login">Ya tengo cuenta</a>
      </div>
    </section>
    <div class="spacer"></div>
  </div>"""


def _integration_details() -> str:
    return """
      <details class="integration">
        <summary>Modo integración (avanzado, API)</summary>
        <p class="hint">Solo para integraciones por API con credenciales de tenant emitidas por DatePASS. Los negocios normales deben <a href="/signup">crear una cuenta</a>.</p>
        <div class="field"><label for="tenant-id">Tenant ID</label><input id="tenant-id" autocomplete="off" placeholder="tenant-..." /></div>
        <div class="field"><label for="tenant-key">API key del tenant</label><input id="tenant-key" type="password" autocomplete="off" /></div>
      </details>"""


def _b2b_panel(saas: bool) -> str:
    integration = "" if saas else _integration_details()
    passes_link = '<a class="btn ghost" href="/passes">Ver todos mis pases</a>' if saas else ""
    return f"""
  <div id="panel-b2b" hidden>
    <form id="b2b-form">
      <section class="card">
        <h2 id="b2b-title"></h2>
        <p class="hint" id="b2b-desc"></p>
        <div id="b2b-fields"></div>
        <div id="b2b-extras"></div>
        {integration}
      </section>
      <div class="actions"><button class="btn" id="b2b-submit" type="submit">Crear pase</button></div>
      <div id="b2b-status" class="status"></div>
    </form>
    <section class="card" id="b2b-success" hidden>
      <h2>Pase creado 🎉</h2>
      <p class="hint">ID: <span id="success-id"></span></p>
      <div class="actions">
        <a class="btn" id="link-wallet" href="#">Agregar a Apple Wallet (.pkpass)</a>
        <a class="btn ghost" id="link-preview" href="#">Ver vista previa / compartir</a>
        <button class="btn ghost" id="copy-preview" type="button">Copiar link para el cliente</button>
        <button class="btn ghost" id="create-another" type="button">Crear otro pase</button>
        {passes_link}
      </div>
      <p class="hint">La vista previa es una aproximación; el diseño final lo define Apple Wallet en el iPhone.</p>
    </section>
  </div>"""


def create_hub_page(datepass_templates: list[dict[str, str]], products: list[dict], account: dict | None = None) -> str:
    saas = account is not None
    examples = {product_id: fixture["fields"] for product_id, fixture in DEMO_PASSES.items()}
    payload = json.dumps(
        {
            "mode": "saas" if saas else "public",
            "templates": datepass_templates,
            "products": products,
            "examples": examples,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")
    lead = (
        "Elige el tipo de pase para tus clientes. Se firma para Apple Wallet al instante."
        if saas
        else "Crea una invitación DatePass gratis, o inicia sesión con tu cuenta de negocio para crear pases de Apple Wallet."
    )
    body = f"""
  <h1>Crea un pase</h1>
  <p class="lead">{lead}</p>
  <section class="card">
    <h2>Tipo de tarjeta</h2>
    <div class="types">{_type_tiles(products)}</div>
  </section>
  <div class="spacer"></div>
{_datepass_panel(datepass_templates)}
{"" if saas else _cta_panel()}
{_b2b_panel(saas)}
<script>const data = {payload};</script>
<script>{_JS}</script>"""
    return page_shell(
        "Crear pase",
        body,
        account=account,
        active="/create",
        extra_head=f"<style>{_EXTRA_CSS}</style>",
    )
