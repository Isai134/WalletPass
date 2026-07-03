from __future__ import annotations

import html
import json


def page(title: str, headline: str, body: str, invitation_id: str | None = None, action: str | None = None, link_url: str | None = None, link_label: str = "Download Wallet pass") -> str:
    safe_title = html.escape(title)
    safe_headline = html.escape(headline)
    safe_body = html.escape(body)
    action_form = ""
    link = ""
    if link_url:
        link = f'<a class="button" href="{html.escape(link_url)}">{html.escape(link_label)}</a>'
    if invitation_id and action:
        label = "Accept invitation ❤️" if action == "accept" else "Decline invitation"
        action_form = f"""
        <form method="post" action="/api/respond/{html.escape(invitation_id)}">
          <input type="hidden" name="action" value="{html.escape(action)}" />
          <button type="submit">{label}</button>
        </form>
        """
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{safe_title} · DatePass</title>
<style>
:root {{ color-scheme: dark; font-family: -apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",sans-serif; }}
body {{ margin:0; min-height:100vh; display:grid; place-items:center; background:radial-gradient(circle at top,#2a2e3e,#11131a 62%); color:#fff; }}
.card {{ width:min(88vw,420px); padding:30px; border:1px solid rgba(255,255,255,.16); border-radius:28px; background:rgba(28,31,42,.78); backdrop-filter:blur(18px); box-shadow:0 20px 70px rgba(0,0,0,.42); }}
.kicker {{ color:#bfc5d3; font-size:12px; letter-spacing:.18em; text-transform:uppercase; }}
h1 {{ font-size:32px; margin:12px 0; }} p {{ color:#d8dce7; line-height:1.55; }}
button,a.button {{ display:block; width:100%; box-sizing:border-box; margin-top:22px; border:0; border-radius:16px; padding:15px; background:#fff; color:#141620; text-decoration:none; text-align:center; font-size:16px; font-weight:700; cursor:pointer; }}
.small {{ margin-top:18px; color:#aab0bf; font-size:13px; }}
</style>
</head>
<body><main class="card"><div class="kicker">DatePass · FR-2026</div><h1>{safe_headline}</h1><p>{safe_body}</p>{action_form}{link}<p class="small">Designed with code. Delivered through Apple Wallet.</p></main></body>
</html>"""


def admin_memory_form() -> str:
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>New Memory · DatePass</title>
<style>
:root { color-scheme: dark; font-family: -apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",sans-serif; background:#0f1016; color:#fff; }
* { box-sizing:border-box; }
body { margin:0; min-height:100vh; background:linear-gradient(135deg,#101119 0%,#231b25 48%,#151217 100%); }
main { width:min(1120px,100%); margin:0 auto; padding:clamp(18px,4vw,48px); display:grid; grid-template-columns:minmax(0,1.05fr) minmax(280px,.95fr); gap:24px; align-items:start; }
.panel { border:1px solid rgba(255,255,255,.13); border-radius:22px; background:rgba(20,20,28,.78); box-shadow:0 24px 90px rgba(0,0,0,.36); backdrop-filter:blur(18px); }
.form { padding:24px; }
.preview { overflow:hidden; position:sticky; top:24px; }
.photo { aspect-ratio:1/1; background:#161820; display:grid; place-items:center; color:#aeb3c2; }
.photo img { width:100%; height:100%; object-fit:cover; display:none; }
.summary { padding:22px; }
.kicker { color:#e3bfa8; font-size:12px; letter-spacing:.18em; text-transform:uppercase; font-weight:700; }
h1 { font-size:clamp(32px,6vw,62px); line-height:.96; margin:8px 0 16px; letter-spacing:0; }
h2 { margin:0 0 8px; font-size:24px; }
p { color:#d8d8df; line-height:1.55; }
label { display:block; color:#c9ccd6; font-size:13px; font-weight:700; margin:15px 0 7px; }
input,textarea,select { width:100%; border:1px solid rgba(255,255,255,.16); border-radius:14px; background:rgba(255,255,255,.07); color:#fff; padding:13px 14px; font:inherit; outline:none; }
textarea { min-height:112px; resize:vertical; }
input:focus,textarea:focus,select:focus { border-color:#e3bfa8; box-shadow:0 0 0 3px rgba(227,191,168,.16); }
.grid { display:grid; grid-template-columns:1fr 150px; gap:14px; }
.actions { display:flex; align-items:center; gap:12px; margin-top:20px; flex-wrap:wrap; }
button { border:0; border-radius:16px; padding:14px 18px; background:#fff; color:#11131a; font-weight:800; font-size:15px; cursor:pointer; }
button:disabled { opacity:.62; cursor:wait; }
.status { min-height:24px; color:#e3bfa8; font-size:14px; }
.error { color:#ffb3b3; }
.hint { color:#aeb3c2; font-size:13px; margin-top:8px; }
@media (max-width: 820px) {
  main { grid-template-columns:1fr; }
  .preview { position:static; order:-1; }
  .grid { grid-template-columns:1fr; }
}
</style>
</head>
<body>
<main>
  <section class="panel form">
    <div class="kicker">DatePass Memories</div>
    <h1>Create Memory</h1>
    <p>Private Wallet pass creator. Your Creator API Key is used only in this page session and is never stored.</p>
    <form id="memory-form">
      <label for="creator-key">Creator API Key</label>
      <input id="creator-key" name="creator_key" type="password" autocomplete="off" required />
      <label for="recipient-name">Her name</label>
      <input id="recipient-name" name="recipient_name" value="Coco" maxlength="80" required />
      <label for="title">Memory title</label>
      <input id="title" name="title" value="Our First Date" maxlength="80" required />
      <div class="grid">
        <div>
          <label for="date">Date</label>
          <input id="date" name="date" type="datetime-local" value="2026-06-23T13:00" required />
        </div>
        <div>
          <label for="memory-number">Memory number</label>
          <input id="memory-number" name="memory_number" type="number" min="1" max="999" value="1" required />
        </div>
      </div>
      <label for="place">Place</label>
      <input id="place" name="place" value="Nolitas, 1pm" maxlength="140" required />
      <label for="message">Message</label>
      <textarea id="message" name="message" maxlength="600" required>He preparado este recuerdo para recordar nuestra primera cita oficial</textarea>
      <label for="theme">Theme</label>
      <select id="theme" name="theme">
        <option value="midnight-romance">midnight-romance</option>
      </select>
      <label for="photo">Photo</label>
      <input id="photo" name="photo" type="file" accept="image/jpeg,image/png" required />
      <div class="hint">JPEG or PNG, up to 10 MB.</div>
      <div class="actions">
        <button id="submit" type="submit">Create Memory</button>
        <span id="status" class="status"></span>
      </div>
    </form>
  </section>
  <aside class="panel preview">
    <div class="photo"><span id="empty-photo">Select a photo</span><img id="preview-img" alt="Selected memory photo" /></div>
    <div class="summary">
      <div class="kicker">Memory #001</div>
      <h2 id="preview-title">Our First Date</h2>
      <p id="preview-meta">Franco + Coco · Nolitas, 1pm</p>
      <p id="preview-message">He preparado este recuerdo para recordar nuestra primera cita oficial</p>
    </div>
  </aside>
</main>
<script>
const form = document.getElementById("memory-form");
const statusEl = document.getElementById("status");
const submit = document.getElementById("submit");
const photo = document.getElementById("photo");
const img = document.getElementById("preview-img");
const emptyPhoto = document.getElementById("empty-photo");
const title = document.getElementById("title");
const recipient = document.getElementById("recipient-name");
const place = document.getElementById("place");
const message = document.getElementById("message");
const memoryNumber = document.getElementById("memory-number");

function setStatus(text, isError = false) {
  statusEl.textContent = text;
  statusEl.className = isError ? "status error" : "status";
}
function updatePreview() {
  document.getElementById("preview-title").textContent = title.value || "Untitled Memory";
  document.getElementById("preview-meta").textContent = `Franco + ${recipient.value || "Someone"} · ${place.value || "Somewhere"}`;
  document.getElementById("preview-message").textContent = message.value || "";
  document.querySelector(".summary .kicker").textContent = `Memory #${String(memoryNumber.value || 1).padStart(3, "0")}`;
}
[title, recipient, place, message, memoryNumber].forEach((el) => el.addEventListener("input", updatePreview));
photo.addEventListener("change", () => {
  const file = photo.files[0];
  if (!file) return;
  img.src = URL.createObjectURL(file);
  img.style.display = "block";
  emptyPhoto.style.display = "none";
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const key = document.getElementById("creator-key").value.trim();
  const data = new FormData(form);
  data.delete("creator_key");
  submit.disabled = true;
  setStatus("Uploading photo...");
  try {
    setTimeout(() => setStatus("Creating Wallet pass..."), 250);
    const response = await fetch("/memories", {
      method: "POST",
      headers: {"X-DatePass-Creator-Key": key},
      body: data
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "Unable to create memory");
    setStatus("Signing pass...");
    window.location.assign(payload.preview_url);
  } catch (error) {
    setStatus(error.message, true);
    submit.disabled = false;
  }
});
</script>
</body>
</html>"""


def memory_preview(memory: dict, photo_url: str, pass_url: str) -> str:
    title = html.escape(memory.get("title", "DatePass Memory"))
    partner = html.escape(memory.get("partner_name", ""))
    place = html.escape(memory.get("place", ""))
    story = html.escape(memory.get("story", ""))
    memory_number = int(memory.get("memory_number") or 1)
    date = html.escape(memory.get("memory_date", ""))
    memory_id = html.escape(memory["id"])
    safe_photo_url = html.escape(photo_url)
    safe_pass_url = html.escape(pass_url)
    payload = json.dumps({"passUrl": pass_url})
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{title} · DatePass</title>
<style>
:root {{ color-scheme: dark; font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",sans-serif; background:#101119; color:#fff; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; min-height:100vh; display:grid; place-items:center; padding:24px; background:linear-gradient(135deg,#101119,#251b24 54%,#121219); }}
main {{ width:min(980px,100%); display:grid; grid-template-columns:minmax(0,1fr) minmax(300px,.78fr); gap:22px; }}
.media,.details {{ border:1px solid rgba(255,255,255,.13); border-radius:22px; background:rgba(21,21,29,.78); overflow:hidden; box-shadow:0 24px 90px rgba(0,0,0,.36); }}
img {{ width:100%; height:100%; object-fit:cover; display:block; min-height:420px; }}
.details {{ padding:26px; }}
.kicker {{ color:#e3bfa8; font-size:12px; letter-spacing:.18em; text-transform:uppercase; font-weight:800; }}
h1 {{ font-size:clamp(34px,6vw,60px); line-height:.96; margin:10px 0 16px; }}
p {{ color:#dbdce4; line-height:1.55; }}
.meta {{ color:#b9becb; }}
.id {{ overflow-wrap:anywhere; color:#9fa5b5; font-size:13px; }}
.actions {{ display:grid; gap:10px; margin-top:22px; }}
a,button {{ width:100%; border:0; border-radius:16px; padding:14px 16px; text-align:center; font:inherit; font-weight:800; cursor:pointer; text-decoration:none; }}
a.primary {{ background:#fff; color:#11131a; }}
a.secondary,button {{ background:rgba(255,255,255,.09); color:#fff; border:1px solid rgba(255,255,255,.14); }}
@media (max-width: 760px) {{ main {{ grid-template-columns:1fr; }} img {{ min-height:320px; }} }}
</style>
</head>
<body>
<main>
  <section class="media"><img src="{safe_photo_url}" alt="Memory photo" /></section>
  <section class="details">
    <div class="kicker">DatePass Memories · #{memory_number:03d}</div>
    <h1>{title}</h1>
    <p class="meta">Franco + {partner}<br />{date}<br />{place}</p>
    <p>{story}</p>
    <p class="id">ID: {memory_id}</p>
    <div class="actions">
      <a class="primary" href="{safe_pass_url}">Add to Apple Wallet</a>
      <a class="secondary" href="{safe_pass_url}">Download .pkpass</a>
      <button id="copy" type="button">Copy pass link</button>
    </div>
  </section>
</main>
<script>
const data = {payload};
document.getElementById("copy").addEventListener("click", async () => {{
  await navigator.clipboard.writeText(data.passUrl);
  document.getElementById("copy").textContent = "Copied";
}});
</script>
</body>
</html>"""


def _safe(value: object) -> str:
    return html.escape(str(value or ""))


def datepass_create_form(templates: list[dict[str, str]]) -> str:
    template_cards = "\n".join(
        f"""
        <label class="template-card" style="--accent:{_safe(template['accent'])}">
          <input type="radio" name="template_id" value="{_safe(template['id'])}" {"checked" if index == 0 else ""} />
          <span class="template-name">{_safe(template['name'])}</span>
          <span class="template-mood">{_safe(template['mood'])}</span>
        </label>
        """
        for index, template in enumerate(templates)
    )
    payload = json.dumps({"templates": templates})
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover" />
<title>Crear DatePass</title>
<style>
:root {{ color-scheme: dark; font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",sans-serif; background:#11141b; color:#fff; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; min-height:100vh; background:#11141b; color:#fff; }}
main {{ width:min(480px,100%); margin:0 auto; padding:22px 18px 36px; }}
.top {{ display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:18px; }}
.brand {{ font-weight:900; letter-spacing:.04em; }}
.pill {{ border:1px solid rgba(255,255,255,.14); color:#c9cfdb; border-radius:999px; padding:8px 10px; font-size:12px; }}
h1 {{ margin:10px 0 18px; font-size:36px; line-height:1; letter-spacing:0; }}
form {{ display:grid; gap:16px; }}
.section {{ border:1px solid rgba(255,255,255,.12); background:#181c25; border-radius:22px; padding:16px; }}
.section-title {{ margin:0 0 12px; color:#bfc7d8; font-size:12px; text-transform:uppercase; letter-spacing:.14em; font-weight:800; }}
.templates {{ display:grid; gap:10px; }}
.template-card {{ position:relative; display:grid; gap:4px; border:1px solid rgba(255,255,255,.12); border-radius:18px; padding:14px; background:linear-gradient(135deg,rgba(255,255,255,.07),rgba(255,255,255,.02)); cursor:pointer; }}
.template-card:has(input:checked) {{ border-color:var(--accent); box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 25%,transparent); }}
.template-card input[type="radio"] {{ position:absolute; inset:0; width:100%; height:100%; margin:0; opacity:0; cursor:pointer; }}
.template-name {{ font-weight:900; }}
.template-mood {{ color:#b8c0cf; font-size:13px; line-height:1.35; }}
.field {{ display:grid; gap:7px; margin-top:12px; }}
.field label {{ color:#c9cfdb; font-size:13px; font-weight:800; }}
input,textarea,select {{ display:block; position:relative; z-index:1; width:100%; min-height:48px; border:1px solid rgba(255,255,255,.14); border-radius:14px; background:#10131a; color:#fff; padding:13px 14px; font:inherit; outline:none; user-select:text; -webkit-user-select:text; }}
textarea {{ min-height:110px; resize:vertical; }}
input:focus,textarea:focus,select:focus {{ border-color:#ffb4a2; box-shadow:0 0 0 3px rgba(255,180,162,.16); }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
.plans {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
.plan {{ position:relative; display:grid; gap:4px; border:1px solid rgba(255,255,255,.12); border-radius:16px; padding:13px; background:#10131a; cursor:pointer; }}
.plan input {{ position:absolute; opacity:0; }}
.plan:has(input:checked) {{ border-color:#ffb4a2; }}
.plan strong {{ font-size:14px; }}
.plan span {{ color:#aeb6c8; font-size:12px; }}
button {{ width:100%; border:0; border-radius:17px; padding:15px 18px; background:#fff; color:#11141b; font-weight:900; font-size:16px; cursor:pointer; }}
button:disabled {{ opacity:.62; cursor:wait; }}
.status {{ min-height:22px; color:#ffb4a2; font-size:14px; }}
.error {{ color:#ffb4b4; }}
@media (max-width:360px) {{ .grid,.plans {{ grid-template-columns:1fr; }} h1 {{ font-size:32px; }} }}
</style>
</head>
<body>
<main>
  <div class="top"><div class="brand">DatePass</div><div class="pill">Mobile beta</div></div>
  <h1>Crea una invitacion</h1>
  <form id="datepass-form">
    <section class="section">
      <p class="section-title">Plantilla</p>
      <div class="templates">{template_cards}</div>
    </section>
    <section class="section">
      <p class="section-title">Detalles</p>
      <div class="grid">
        <div class="field"><label for="creator-name">Tu nombre</label><input id="creator-name" name="creator_name" maxlength="80" placeholder="Ej. Franco" autocomplete="name" required /></div>
        <div class="field"><label for="recipient-name">Su nombre</label><input id="recipient-name" name="recipient_name" maxlength="80" placeholder="Ej. Coco" autocomplete="off" required /></div>
      </div>
      <div class="field"><label for="creator-contact">Contacto para avisos</label><input id="creator-contact" name="creator_contact" maxlength="120" placeholder="email o telefono" inputmode="email" /></div>
      <div class="field"><label for="date">Fecha y hora</label><input id="date" name="date" type="datetime-local" required /></div>
      <div class="field"><label for="place">Lugar</label><input id="place" name="place" maxlength="140" placeholder="Ej. Nolitas" required /></div>
      <div class="field"><label for="message">Mensaje</label><textarea id="message" name="message" maxlength="600" placeholder="Escribe la invitacion..." required></textarea></div>
    </section>
    <section class="section">
      <p class="section-title">Version</p>
      <div class="plans">
        <label class="plan"><input type="radio" name="plan" value="free" checked /><strong>Gratis</strong><span>Link y estado</span></label>
        <label class="plan"><input type="radio" name="plan" value="paid" /><strong>Paid demo</strong><span>Activa pago demo</span></label>
      </div>
    </section>
    <button id="submit" type="submit">Crear DatePass</button>
    <div id="status" class="status"></div>
  </form>
</main>
<script>
const data = {payload};
const form = document.getElementById("datepass-form");
const submit = document.getElementById("submit");
const statusEl = document.getElementById("status");
function setStatus(text, isError = false) {{
  statusEl.textContent = text;
  statusEl.className = isError ? "status error" : "status";
}}
form.addEventListener("submit", async (event) => {{
  event.preventDefault();
  submit.disabled = true;
  setStatus("Creando...");
  try {{
    const response = await fetch("/api/datepasses", {{ method:"POST", body:new FormData(form) }});
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "No se pudo crear");
    window.location.assign(payload.manage_url);
  }} catch (error) {{
    setStatus(error.message, true);
    submit.disabled = false;
  }}
}});
</script>
</body>
</html>"""


def datepass_public_page(datepass: dict, template: dict, action_url: str, pass_url: str, complete_url: str, dynamic_ready: bool) -> str:
    status = datepass.get("status", "")
    status_label = {
        "pending_payment": "Pago pendiente",
        "pending_response": "Esperando respuesta",
        "accepted": "Aceptada",
        "declined": "Rechazada",
        "change_requested": "Cambio propuesto",
        "completed": "Completed",
    }.get(status, status)
    disabled = status in {"pending_payment", "declined", "completed"}
    token = _safe(datepass.get("recipient_token"))
    action_forms = ""
    if not disabled and status in {"pending_response", "change_requested"}:
        action_forms = f"""
        <form method="post" action="{_safe(action_url)}">
          <input type="hidden" name="recipient_token" value="{token}" />
          <input type="hidden" name="action" value="accept" />
          <button class="primary" type="submit">Aceptar</button>
        </form>
        <form method="post" action="{_safe(action_url)}">
          <input type="hidden" name="recipient_token" value="{token}" />
          <input type="hidden" name="action" value="decline" />
          <button class="secondary" type="submit">Rechazar</button>
        </form>
        <details>
          <summary>Proponer cambio</summary>
          <form class="proposal" method="post" action="{_safe(action_url)}">
            <input type="hidden" name="recipient_token" value="{token}" />
            <input type="hidden" name="action" value="propose" />
            <label>Nueva fecha y hora<input name="proposed_date" type="datetime-local" /></label>
            <label>Nuevo lugar<input name="proposed_place" maxlength="140" /></label>
            <label>Nota<textarea name="note" maxlength="500"></textarea></label>
            <button class="primary" type="submit">Enviar propuesta</button>
          </form>
        </details>
        """
    dynamic = ""
    if status == "accepted" and dynamic_ready:
        dynamic = f"""
        <section class="dynamic">
          <p class="eyebrow">Hoy</p>
          <h2>Dinámica desbloqueada</h2>
          <p>Elige una foto, una frase y conviertan esta cita en un DatePass Completed.</p>
          <a class="primary link" href="{_safe(complete_url)}">Crear Completed</a>
        </section>
        """
    elif status == "accepted":
        dynamic = '<section class="dynamic"><p class="eyebrow">Confirmada</p><h2>La dinámica aparece el día de la cita.</h2></section>'
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover" />
<title>DatePass para {_safe(datepass.get("recipient_name"))}</title>
<style>
:root {{ color-scheme: dark; font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",sans-serif; background:#11141b; color:#fff; --accent:{_safe(template.get("accent"))}; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; min-height:100vh; background:linear-gradient(180deg,#10131a,#181b24); }}
main {{ width:min(480px,100%); margin:0 auto; padding:22px 18px 34px; }}
.pass {{ border:1px solid rgba(255,255,255,.14); border-radius:26px; padding:22px; background:#1a1f2a; box-shadow:0 24px 80px rgba(0,0,0,.32); }}
.eyebrow {{ margin:0 0 12px; color:var(--accent); font-size:12px; text-transform:uppercase; letter-spacing:.14em; font-weight:900; }}
h1 {{ margin:0 0 16px; font-size:38px; line-height:1; letter-spacing:0; }}
h2 {{ margin:0 0 10px; font-size:24px; }}
p {{ color:#d7dce8; line-height:1.5; }}
.meta {{ display:grid; gap:8px; margin:18px 0; color:#c4cbda; }}
.chip {{ display:inline-flex; width:max-content; border:1px solid rgba(255,255,255,.14); border-radius:999px; padding:8px 11px; color:#fff; }}
.actions {{ display:grid; gap:10px; margin-top:20px; }}
button,.link {{ display:block; width:100%; border:0; border-radius:16px; padding:15px 16px; text-align:center; font:inherit; font-weight:900; cursor:pointer; text-decoration:none; }}
.primary {{ background:#fff; color:#11141b; }}
.secondary {{ background:rgba(255,255,255,.08); color:#fff; border:1px solid rgba(255,255,255,.14); }}
details {{ border:1px solid rgba(255,255,255,.12); border-radius:16px; padding:14px; background:rgba(255,255,255,.05); }}
summary {{ cursor:pointer; font-weight:900; }}
.proposal {{ display:grid; gap:10px; margin-top:12px; }}
label {{ display:grid; gap:6px; color:#cbd2df; font-size:13px; font-weight:800; }}
input,textarea {{ width:100%; border:1px solid rgba(255,255,255,.14); border-radius:13px; background:#10131a; color:#fff; padding:12px; font:inherit; }}
textarea {{ min-height:84px; resize:vertical; }}
.dynamic {{ margin-top:16px; border:1px solid color-mix(in srgb,var(--accent) 38%,transparent); border-radius:22px; padding:18px; background:rgba(255,255,255,.06); }}
</style>
</head>
<body>
<main>
  <section class="pass">
    <p class="eyebrow">{_safe(template.get("name"))}</p>
    <h1>{_safe(datepass.get("creator_name"))} te invita</h1>
    <p>{_safe(datepass.get("message"))}</p>
    <div class="meta">
      <span>{_safe(datepass.get("invitation_date"))}</span>
      <span>{_safe(datepass.get("place"))}</span>
      <span class="chip">{_safe(status_label)}</span>
    </div>
    <div class="actions">{action_forms}<a class="secondary link" href="{_safe(pass_url)}">Agregar a Wallet</a></div>
  </section>
  {dynamic}
</main>
</body>
</html>"""


def creator_status_page(datepass: dict, template: dict, public_url: str, pass_url: str, checkout_url: str | None, complete_url: str, completed_url: str | None) -> str:
    status = datepass.get("status", "")
    change = datepass.get("change_request") or {}
    change_block = ""
    if change:
        change_block = f"""
        <section class="panel">
          <p class="eyebrow">Propuesta</p>
          <p>{_safe(change.get("proposed_date"))}<br />{_safe(change.get("proposed_place"))}<br />{_safe(change.get("note"))}</p>
        </section>
        """
    checkout_block = ""
    if checkout_url:
        checkout_block = f'<a class="primary" href="{_safe(checkout_url)}">Activar pago demo</a>'
    completed_block = ""
    if completed_url:
        completed_block = f'<a class="primary" href="{_safe(completed_url)}">Ver Completed</a>'
    elif status == "accepted":
        completed_block = f'<a class="secondary" href="{_safe(complete_url)}">Abrir cierre con fotos</a>'
    payload = json.dumps({"publicUrl": public_url, "manageUrl": ""})
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover" />
<title>Estado DatePass</title>
<style>
:root {{ color-scheme: dark; font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",sans-serif; background:#11141b; color:#fff; --accent:{_safe(template.get("accent"))}; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; min-height:100vh; background:#11141b; }}
main {{ width:min(480px,100%); margin:0 auto; padding:22px 18px 34px; }}
.panel {{ border:1px solid rgba(255,255,255,.13); border-radius:22px; padding:18px; background:#181c25; margin-bottom:14px; }}
.eyebrow {{ margin:0 0 10px; color:var(--accent); font-size:12px; letter-spacing:.14em; text-transform:uppercase; font-weight:900; }}
h1 {{ margin:0 0 12px; font-size:36px; line-height:1; }}
p {{ color:#d7dce8; line-height:1.5; overflow-wrap:anywhere; }}
.status {{ display:inline-flex; border-radius:999px; padding:8px 11px; background:rgba(255,255,255,.08); color:#fff; }}
.actions {{ display:grid; gap:10px; margin-top:16px; }}
a,button {{ display:block; width:100%; border:0; border-radius:16px; padding:14px 16px; text-align:center; text-decoration:none; font:inherit; font-weight:900; cursor:pointer; }}
.primary {{ background:#fff; color:#11141b; }}
.secondary,button {{ background:rgba(255,255,255,.08); color:#fff; border:1px solid rgba(255,255,255,.14); }}
</style>
</head>
<body>
<main>
  <section class="panel">
    <p class="eyebrow">DatePass</p>
    <h1>{_safe(datepass.get("recipient_name"))}</h1>
    <p>{_safe(datepass.get("invitation_date"))}<br />{_safe(datepass.get("place"))}</p>
    <span class="status">{_safe(status.replace("_", " "))}</span>
    <div class="actions">
      {checkout_block}
      <a class="primary" href="{_safe(public_url)}">Abrir link publico</a>
      <button id="copy" type="button">Copiar link</button>
      <a class="secondary" href="{_safe(pass_url)}">Wallet pass</a>
      {completed_block}
    </div>
  </section>
  {change_block}
</main>
<script>
const data = {payload};
document.getElementById("copy").addEventListener("click", async () => {{
  await navigator.clipboard.writeText(data.publicUrl);
  document.getElementById("copy").textContent = "Copiado";
}});
</script>
</body>
</html>"""


def demo_checkout_page(datepass: dict, action_url: str, creator_token: str) -> str:
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Pago demo</title>
<style>
:root {{ color-scheme: dark; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; background:#11141b; color:#fff; }}
body {{ margin:0; min-height:100vh; display:grid; place-items:center; padding:18px; background:#11141b; }}
main {{ width:min(420px,100%); border:1px solid rgba(255,255,255,.13); border-radius:22px; padding:22px; background:#181c25; }}
h1 {{ margin:0 0 12px; font-size:32px; }}
p {{ color:#d7dce8; line-height:1.5; }}
button {{ width:100%; border:0; border-radius:16px; padding:15px; background:#fff; color:#11141b; font:inherit; font-weight:900; cursor:pointer; }}
</style>
</head>
<body>
<main>
  <h1>Pago demo</h1>
  <p>Activa la version paid para {_safe(datepass.get("recipient_name"))}. La integracion real de checkout queda conectada a este punto.</p>
  <form method="post" action="{_safe(action_url)}">
    <input type="hidden" name="creator_token" value="{_safe(creator_token)}" />
    <button type="submit">Marcar como pagado</button>
  </form>
</main>
</body>
</html>"""


def completed_form(datepass: dict, action_url: str) -> str:
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover" />
<title>Crear Completed</title>
<style>
:root {{ color-scheme: dark; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; background:#11141b; color:#fff; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; min-height:100vh; background:#11141b; }}
main {{ width:min(480px,100%); margin:0 auto; padding:22px 18px 34px; }}
form {{ display:grid; gap:14px; }}
.panel {{ border:1px solid rgba(255,255,255,.13); border-radius:22px; padding:18px; background:#181c25; }}
h1 {{ margin:0 0 12px; font-size:34px; line-height:1; }}
p {{ color:#d7dce8; line-height:1.5; }}
label {{ display:grid; gap:7px; color:#cbd2df; font-size:13px; font-weight:800; }}
input,textarea {{ width:100%; border:1px solid rgba(255,255,255,.14); border-radius:14px; background:#10131a; color:#fff; padding:13px; font:inherit; }}
textarea {{ min-height:104px; resize:vertical; }}
button {{ width:100%; border:0; border-radius:16px; padding:15px; background:#fff; color:#11141b; font:inherit; font-weight:900; cursor:pointer; }}
</style>
</head>
<body>
<main>
  <section class="panel">
    <h1>DatePass Completed</h1>
    <p>{_safe(datepass.get("creator_name"))} + {_safe(datepass.get("recipient_name"))}</p>
    <form method="post" action="{_safe(action_url)}" enctype="multipart/form-data">
      <input type="hidden" name="recipient_token" value="{_safe(datepass.get("recipient_token"))}" />
      <label>Titulo<input name="title" maxlength="80" value="DatePass Completed" required /></label>
      <label>Mensaje<textarea name="message" maxlength="600" required></textarea></label>
      <label>Foto 1<input name="photo1" type="file" accept="image/jpeg,image/png" required /></label>
      <label>Foto 2<input name="photo2" type="file" accept="image/jpeg,image/png" /></label>
      <label>Foto 3<input name="photo3" type="file" accept="image/jpeg,image/png" /></label>
      <button type="submit">Crear Completed</button>
    </form>
  </section>
</main>
</body>
</html>"""


def completed_preview(datepass: dict, photo_urls: list[str], pass_url: str, share_image_url: str) -> str:
    photos = "\n".join(f'<img src="{_safe(url)}" alt="DatePass photo" />' for url in photo_urls)
    payload = json.dumps({"shareImageUrl": share_image_url, "title": datepass.get("completed_title", "DatePass Completed")})
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover" />
<title>DatePass Completed</title>
<style>
:root {{ color-scheme: dark; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; background:#11141b; color:#fff; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; min-height:100vh; background:#11141b; }}
main {{ width:min(520px,100%); margin:0 auto; padding:22px 18px 34px; }}
.gallery {{ display:grid; grid-template-columns:repeat({max(1, min(3, len(photo_urls)))},1fr); gap:8px; margin-bottom:14px; }}
img {{ width:100%; aspect-ratio:1/1; object-fit:cover; border-radius:18px; }}
.panel {{ border:1px solid rgba(255,255,255,.13); border-radius:22px; padding:18px; background:#181c25; }}
h1 {{ margin:0 0 12px; font-size:34px; line-height:1; }}
p {{ color:#d7dce8; line-height:1.5; }}
.actions {{ display:grid; gap:10px; margin-top:16px; }}
a,button {{ display:block; width:100%; border:0; border-radius:16px; padding:14px; text-align:center; text-decoration:none; font:inherit; font-weight:900; cursor:pointer; }}
.primary {{ background:#fff; color:#11141b; }}
.secondary,button {{ background:rgba(255,255,255,.08); color:#fff; border:1px solid rgba(255,255,255,.14); }}
</style>
</head>
<body>
<main>
  <div class="gallery">{photos}</div>
  <section class="panel">
    <h1>{_safe(datepass.get("completed_title", "DatePass Completed"))}</h1>
    <p>{_safe(datepass.get("completed_message"))}</p>
    <div class="actions">
      <a class="primary" href="{_safe(pass_url)}">Agregar a Wallet</a>
      <a class="secondary" href="{_safe(share_image_url)}">Descargar imagen</a>
      <button id="share" type="button">Compartir</button>
    </div>
  </section>
</main>
<script>
const data = {payload};
document.getElementById("share").addEventListener("click", async () => {{
  if (navigator.share) {{
    await navigator.share({{ title:data.title, url:data.shareImageUrl }});
  }} else {{
    await navigator.clipboard.writeText(data.shareImageUrl);
    document.getElementById("share").textContent = "Link copiado";
  }}
}});
</script>
</body>
</html>"""
