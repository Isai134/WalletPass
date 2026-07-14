from __future__ import annotations

"""Soft UI (neomorphism) design system + server-rendered SaaS pages.

Single source of design tokens for the business-facing surface: signup,
login, dashboard, passes, pass detail and settings. The create page reuses
BASE_CSS so the whole SaaS shell reads as one product. Server-rendered
values are always escaped; client JS only writes via textContent/href.
"""

import html
import json


def _safe(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _script_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")


BASE_CSS = """
:root {
  color-scheme: light;
  --bg: #e8ecf4;
  --bg-grad: linear-gradient(160deg, #eef2fa 0%, #e6ebf5 48%, #e9edf6 100%);
  --surface: #edf1f8;
  --surface-raised: #f6f8fd;
  --text: #232a3d;
  --muted: #5f6880;
  --primary: #4c5fe4;
  --primary-press: #4051c9;
  --primary-soft: rgba(76, 95, 228, .14);
  --ok: #2e9e6b;
  --danger: #c8102e;
  --radius-sm: 12px;
  --radius-md: 18px;
  --radius-xl: 26px;
  --shadow-soft: 9px 9px 22px rgba(166, 177, 198, .52), -9px -9px 22px rgba(255, 255, 255, .92);
  --shadow-inset: inset 4px 4px 9px rgba(166, 177, 198, .42), inset -4px -4px 9px rgba(255, 255, 255, .95);
  --shadow-hover: 13px 13px 28px rgba(166, 177, 198, .58), -13px -13px 28px rgba(255, 255, 255, .95);
  --shadow-press: inset 3px 3px 7px rgba(60, 72, 132, .35), inset -2px -2px 6px rgba(255, 255, 255, .25);
  --transition: all .18s ease;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
body { margin: 0; min-height: 100vh; background: var(--bg-grad); background-attachment: fixed; color: var(--text); font-size: 16px; line-height: 1.5; }
.shell { width: min(1080px, 100%); margin: 0 auto; padding: 18px 18px 56px; }
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 12px 0 20px; }
.brand { font-weight: 900; letter-spacing: .04em; font-size: 19px; color: var(--text); text-decoration: none; }
.brand span { color: var(--primary); }
.nav { display: flex; gap: 8px; flex-wrap: wrap; }
.nav a { text-decoration: none; color: var(--muted); font-weight: 700; font-size: 14px; padding: 10px 16px; border-radius: 999px; transition: var(--transition); }
.nav a:hover { color: var(--text); background: var(--primary-soft); }
.nav a.active { color: var(--primary); background: var(--surface); box-shadow: var(--shadow-inset); }
.who { color: var(--muted); font-size: 13px; font-weight: 700; }
h1 { margin: 8px 0 6px; font-size: clamp(26px, 4.5vw, 36px); line-height: 1.08; }
h2 { margin: 0 0 12px; font-size: 20px; }
.lead { margin: 0 0 22px; color: var(--muted); font-size: 15px; max-width: 60ch; }
.card { background: var(--surface); border-radius: var(--radius-xl); box-shadow: var(--shadow-soft); padding: 22px; transition: var(--transition); }
a.card { display: block; text-decoration: none; color: inherit; }
a.card:hover, a.card:focus-visible { box-shadow: var(--shadow-hover); transform: translateY(-2px); outline: none; }
.grid { display: grid; gap: 18px; }
.grid.cols-3 { grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
.grid.cols-2 { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }
.stat .label { color: var(--muted); font-size: 13px; font-weight: 800; text-transform: uppercase; letter-spacing: .1em; }
.stat .value { font-size: 38px; font-weight: 900; line-height: 1.1; margin-top: 6px; }
.stat .sub { color: var(--muted); font-size: 13px; margin-top: 4px; }
.btn { display: inline-block; width: 100%; border: 0; border-radius: 999px; padding: 15px 22px; background: var(--primary); color: #fff; font: inherit; font-weight: 800; font-size: 15px; text-align: center; text-decoration: none; cursor: pointer; box-shadow: 6px 6px 16px rgba(76, 95, 228, .32), -4px -4px 12px rgba(255, 255, 255, .8); transition: var(--transition); }
.btn:hover { background: var(--primary-press); }
.btn:active { transform: translateY(1px); box-shadow: var(--shadow-press); }
.btn:disabled { opacity: .6; cursor: wait; }
.btn.ghost { background: var(--surface); color: var(--text); box-shadow: var(--shadow-soft); }
.btn.ghost:hover { color: var(--primary); background: var(--surface-raised); }
.btn.slim { width: auto; padding: 11px 18px; font-size: 14px; }
.field { display: grid; gap: 7px; margin-top: 14px; }
.field label { color: var(--text); font-size: 13.5px; font-weight: 800; }
.input, input, textarea, select { display: block; width: 100%; min-height: 50px; border: 0; border-radius: var(--radius-md); background: var(--surface); color: var(--text); box-shadow: var(--shadow-inset); padding: 13px 16px; font: inherit; outline: none; transition: var(--transition); }
textarea { min-height: 100px; resize: vertical; }
input:focus, textarea:focus, select:focus { box-shadow: var(--shadow-inset), 0 0 0 3px var(--primary-soft); }
input::placeholder, textarea::placeholder { color: #9aa3b8; }
.hint { color: var(--muted); font-size: 13px; line-height: 1.5; margin: 10px 0 0; }
.status { min-height: 22px; color: var(--primary); font-size: 14px; font-weight: 700; margin-top: 10px; }
.status.error { color: var(--danger); }
.badge { display: inline-flex; align-items: center; border-radius: 999px; padding: 5px 12px; font-size: 12px; font-weight: 800; letter-spacing: .04em; background: var(--primary-soft); color: var(--primary); }
.badge.ok { background: rgba(46, 158, 107, .14); color: var(--ok); }
.badge.off { background: rgba(95, 104, 128, .14); color: var(--muted); }
.rows { display: grid; gap: 12px; }
.row { display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; background: var(--surface); border-radius: var(--radius-md); box-shadow: var(--shadow-soft); padding: 16px 18px; text-decoration: none; color: inherit; transition: var(--transition); }
a.row:hover, a.row:focus-visible { box-shadow: var(--shadow-hover); transform: translateY(-2px); outline: none; }
.row .title { font-weight: 800; }
.row .meta { color: var(--muted); font-size: 13px; }
.auth-wrap { min-height: 86vh; display: grid; place-items: center; }
.auth-card { width: min(460px, 100%); }
.auth-card h1 { text-align: center; }
.auth-card .lead { text-align: center; margin-left: auto; margin-right: auto; }
.actions { display: grid; gap: 12px; margin-top: 18px; }
.split { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.kv { display: grid; gap: 10px; margin: 14px 0 0; }
.kv div { display: flex; justify-content: space-between; gap: 14px; flex-wrap: wrap; border-radius: var(--radius-sm); background: var(--surface-raised); box-shadow: var(--shadow-inset); padding: 11px 14px; }
.kv dt { color: var(--muted); font-size: 13px; font-weight: 800; margin: 0; }
.kv dd { margin: 0; font-weight: 700; font-size: 14px; overflow-wrap: anywhere; text-align: right; }
.spacer { height: 20px; }
.empty { text-align: center; color: var(--muted); padding: 30px 10px; }
@media (max-width: 720px) {
  .shell { padding: 14px 14px 44px; }
  .topbar { padding-bottom: 12px; }
  .nav { width: 100%; justify-content: space-between; gap: 4px; }
  .nav a { padding: 9px 12px; font-size: 13px; }
  .split { grid-template-columns: 1fr; }
  .kv dd { text-align: left; }
}
"""

_NAV_ITEMS = (
    ("/dashboard", "Dashboard"),
    ("/create", "Crear pase"),
    ("/passes", "Mis pases"),
    ("/branding", "Marca"),
    ("/settings", "Ajustes"),
)


def page_shell(title: str, body: str, account: dict | None = None, active: str = "", extra_head: str = "") -> str:
    if account:
        links = "".join(
            f'<a href="{href}"{" class=\"active\"" if href == active else ""}>{label}</a>'
            for href, label in _NAV_ITEMS
        )
        nav = f"""
    <nav class="nav" aria-label="Principal">{links}<a href="/logout">Salir</a></nav>
    <span class="who">{_safe(account["tenant"].get("name"))}</span>"""
    else:
        nav = """
    <nav class="nav" aria-label="Principal"><a href="/login">Entrar</a><a href="/signup" class="active">Crear cuenta</a></nav>"""
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover" />
<title>{_safe(title)} · DatePASS</title>
<style>{BASE_CSS}</style>
{extra_head}
</head>
<body>
<div class="shell">
  <header class="topbar">
    <a class="brand" href="{'/dashboard' if account else '/'}">Date<span>PASS</span></a>{nav}
  </header>
{body}
</div>
</body>
</html>"""


_AUTH_JS = """
function wireAuthForm(formId, endpoint) {
  const form = document.getElementById(formId);
  const submit = form.querySelector("button[type=submit]");
  const statusEl = form.querySelector(".status");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    statusEl.className = "status";
    statusEl.textContent = "Un momento...";
    const body = {};
    new FormData(form).forEach((value, key) => { body[key] = String(value).trim(); });
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      let payload = {};
      try { payload = await response.json(); } catch (err) { payload = {}; }
      if (!response.ok) {
        const detail = payload.detail;
        throw new Error(typeof detail === "string" ? detail
          : Array.isArray(detail) ? detail.map((d) => d.msg).join(" · ")
          : "No se pudo completar (HTTP " + response.status + ")");
      }
      window.location.assign("/dashboard");
    } catch (error) {
      statusEl.textContent = error.message;
      statusEl.className = "status error";
      submit.disabled = false;
    }
  });
}
"""

_VERTICALS = (
    ("loyalty", "Café / retail / lealtad"),
    ("gym", "Gimnasio / club deportivo"),
    ("pilates", "Estudio de pilates / yoga"),
    ("wellness", "Spa / belleza / bienestar"),
    ("events", "Eventos"),
    ("romantic", "Romántico / personal"),
)


def signup_page(requires_invite: bool) -> str:
    verticals = "".join(f'<option value="{v}">{_safe(label)}</option>' for v, label in _VERTICALS)
    invite = (
        """
      <div class="field"><label for="invite_code">Código de invitación</label>
      <input id="invite_code" name="invite_code" maxlength="80" required autocomplete="off" /></div>"""
        if requires_invite
        else ""
    )
    body = f"""
  <div class="auth-wrap"><section class="card auth-card">
    <h1>Crea tu cuenta</h1>
    <p class="lead">Pases de Apple Wallet para tu negocio: membresías, lealtad, cupones y eventos.</p>
    <form id="signup-form">
      <div class="field"><label for="owner_name">Tu nombre</label>
      <input id="owner_name" name="owner_name" maxlength="80" required autocomplete="name" /></div>
      <div class="field"><label for="business_name">Nombre del negocio</label>
      <input id="business_name" name="business_name" maxlength="80" required autocomplete="organization" /></div>
      <div class="field"><label for="vertical">Tipo de negocio</label>
      <select id="vertical" name="vertical">{verticals}</select></div>
      <div class="split">
        <div class="field"><label for="email">Email</label>
        <input id="email" name="email" type="email" maxlength="120" required autocomplete="email" /></div>
        <div class="field"><label for="password">Contraseña</label>
        <input id="password" name="password" type="password" minlength="8" maxlength="128" required autocomplete="new-password" /></div>
      </div>
      <div class="split">
        <div class="field"><label for="phone">Teléfono · opcional</label>
        <input id="phone" name="phone" maxlength="30" autocomplete="tel" /></div>
        <div class="field"><label for="website">Sitio web · opcional</label>
        <input id="website" name="website" maxlength="160" inputmode="url" placeholder="https://" /></div>
      </div>{invite}
      <div class="actions">
        <button class="btn" type="submit">Crear mi cuenta</button>
        <a class="btn ghost" href="/login">Ya tengo cuenta</a>
      </div>
      <p class="status"></p>
    </form>
  </section></div>
<script>{_AUTH_JS}wireAuthForm("signup-form", "/api/auth/signup");</script>"""
    return page_shell("Crear cuenta", body)


def login_page() -> str:
    body = f"""
  <div class="auth-wrap"><section class="card auth-card">
    <h1>Bienvenido</h1>
    <p class="lead">Entra para gestionar los pases de tu negocio.</p>
    <form id="login-form">
      <div class="field"><label for="email">Email</label>
      <input id="email" name="email" type="email" maxlength="120" required autocomplete="email" /></div>
      <div class="field"><label for="password">Contraseña</label>
      <input id="password" name="password" type="password" maxlength="128" required autocomplete="current-password" /></div>
      <div class="actions">
        <button class="btn" type="submit">Entrar</button>
        <a class="btn ghost" href="/signup">Crear una cuenta nueva</a>
      </div>
      <p class="status"></p>
    </form>
  </section></div>
<script>{_AUTH_JS}wireAuthForm("login-form", "/api/auth/login");</script>"""
    return page_shell("Entrar", body)


def _status_badge(status: str) -> str:
    if status == "active":
        return '<span class="badge ok">Activo</span>'
    return f'<span class="badge off">{_safe(status or "—")}</span>'


def _pass_rows(passes: list[dict], empty_text: str) -> str:
    if not passes:
        return f'<div class="empty">{_safe(empty_text)}</div>'
    rows = []
    for item in passes:
        rows.append(f"""
      <a class="row" href="/passes/{_safe(item['id'])}">
        <div><div class="title">{_safe(item.get('display_name') or item.get('product_id'))}</div>
        <div class="meta">{_safe(item.get('created_at', '')[:10])} · {_safe(item.get('holder') or '')}</div></div>
        {_status_badge(item.get('status', ''))}
      </a>""")
    return f'<div class="rows">{"".join(rows)}</div>'


def dashboard_page(account: dict, stats: dict, recent: list[dict]) -> str:
    tenant = account["tenant"]
    body = f"""
  <h1>Hola, {_safe(account["user"].get("name", "").split(" ")[0])}</h1>
  <p class="lead">{_safe(tenant.get("name"))} · plan {_safe(tenant.get("plan", "starter"))} · {_status_badge(tenant.get("status", ""))}</p>
  <div class="grid cols-3">
    <section class="card stat"><div class="label">Pases creados</div><div class="value">{int(stats.get("total", 0))}</div><div class="sub">en total</div></section>
    <section class="card stat"><div class="label">Pases activos</div><div class="value">{int(stats.get("active", 0))}</div><div class="sub">visibles para clientes</div></section>
    <section class="card stat"><div class="label">Acciones</div>
      <div class="actions">
        <a class="btn" href="/create">Crear nuevo pase</a>
        <a class="btn ghost" href="/passes">Ver mis pases</a>
      </div>
    </section>
  </div>
  <div class="spacer"></div>
  <section class="card">
    <h2>Recientes</h2>
    {_pass_rows(recent, "Aún no has creado pases. Crea el primero en un minuto.")}
  </section>"""
    return page_shell("Dashboard", body, account=account, active="/dashboard")


def passes_page(account: dict, passes: list[dict]) -> str:
    body = f"""
  <h1>Mis pases</h1>
  <p class="lead">Todos los pases creados por {_safe(account["tenant"].get("name"))}. Toca uno para ver el detalle, compartirlo o descargarlo.</p>
  <div class="actions" style="max-width:340px"><a class="btn" href="/create">Crear nuevo pase</a></div>
  <div class="spacer"></div>
  {_pass_rows(passes, "Sin pases todavía.")}"""
    return page_shell("Mis pases", body, account=account, active="/passes")


def pass_detail_page(account: dict, item: dict, product_name: str, urls: dict) -> str:
    fields = "".join(
        f"<div><dt>{_safe(key)}</dt><dd>{_safe(value)}</dd></div>"
        for key, value in (item.get("fields") or {}).items()
    )
    payload = _script_json({"previewUrl": urls["preview_url"]})
    body = f"""
  <h1>{_safe(product_name)}</h1>
  <p class="lead">Creado el {_safe(item.get("created_at", "")[:10])} · {_status_badge(item.get("status", ""))}</p>
  <div class="grid cols-2">
    <section class="card">
      <h2>Detalles</h2>
      <dl class="kv">
        <div><dt>Producto</dt><dd>{_safe(item.get("product_id"))}</dd></div>
        <div><dt>ID del pase</dt><dd>{_safe(item.get("id"))}</dd></div>
        <div><dt>Actualizado</dt><dd>{_safe(item.get("updated_at", "")[:10])}</dd></div>
        {fields}
      </dl>
    </section>
    <section class="card">
      <h2>Compartir y Wallet</h2>
      <p class="hint">Comparte el link con tu cliente: desde su iPhone puede ver el pase y agregarlo a Apple Wallet.</p>
      <div class="actions">
        <a class="btn" href="{_safe(urls["pass_url"])}">Descargar para Apple Wallet (.pkpass)</a>
        <a class="btn ghost" href="{_safe(urls["preview_url"])}">Abrir vista previa / compartir</a>
        <button class="btn ghost" id="copy-link" type="button">Copiar link para el cliente</button>
        <a class="btn ghost" href="/passes">Volver a mis pases</a>
      </div>
    </section>
  </div>
<script>
const data = {payload};
document.getElementById("copy-link").addEventListener("click", async () => {{
  await navigator.clipboard.writeText(data.previewUrl);
  document.getElementById("copy-link").textContent = "Link copiado";
}});
</script>"""
    return page_shell("Detalle del pase", body, account=account, active="/passes")


_SETTINGS_JS = """
const form = document.getElementById("settings-form");
const submit = document.getElementById("settings-submit");
const statusEl = document.getElementById("settings-status");
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submit.disabled = true;
  statusEl.className = "status";
  statusEl.textContent = "Guardando...";
  const body = {};
  new FormData(form).forEach((value, key) => { body[key] = String(value).trim(); });
  try {
    const response = await fetch("/api/my/business", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = payload.detail;
      throw new Error(typeof detail === "string" ? detail
        : Array.isArray(detail) ? detail.map((d) => d.msg).join(" · ")
        : "No se pudo guardar");
    }
    statusEl.textContent = "Cambios guardados.";
  } catch (error) {
    statusEl.textContent = error.message;
    statusEl.className = "status error";
  } finally {
    submit.disabled = false;
  }
});
"""


def settings_page(account: dict) -> str:
    tenant = account["tenant"]
    vertical_options = "".join(
        f'<option value="{v}"{" selected" if tenant.get("vertical") == v else ""}>{_safe(label)}</option>'
        for v, label in _VERTICALS
    )
    body = f"""
  <h1>Ajustes del negocio</h1>
  <p class="lead">Plan {_safe(tenant.get("plan", "starter"))} · {_status_badge(tenant.get("status", ""))}</p>
  <section class="card" style="max-width:640px;margin-bottom:20px">
    <h2>Identidad de Apple Wallet</h2>
    <p class="hint">Los colores, logo, icon, strip, thumbnail y ajustes por producto se administran en un panel dedicado con preview en vivo.</p>
    <div class="actions"><a class="btn ghost" href="/branding">Abrir identidad de marca</a></div>
  </section>
  <section class="card" style="max-width:640px">
    <form id="settings-form">
      <div class="field"><label for="name">Nombre del negocio</label>
      <input id="name" name="name" maxlength="80" required value="{_safe(tenant.get("name"))}" /></div>
      <div class="field"><label for="vertical">Tipo de negocio</label>
      <select id="vertical" name="vertical">{vertical_options}</select></div>
      <div class="split">
        <div class="field"><label for="contact_email">Email de contacto</label>
        <input id="contact_email" name="contact_email" type="email" maxlength="120" value="{_safe(tenant.get("contact_email"))}" /></div>
        <div class="field"><label for="phone">Teléfono</label>
        <input id="phone" name="phone" maxlength="30" value="{_safe(tenant.get("phone"))}" /></div>
      </div>
      <div class="split">
        <div class="field"><label for="website">Sitio web</label>
        <input id="website" name="website" maxlength="160" inputmode="url" value="{_safe(tenant.get("website"))}" /></div>
        <div class="field"><label for="brand_color">Color de perfil · legacy</label>
        <input id="brand_color" name="brand_color" maxlength="30" placeholder="#4c5fe4 o rgb(76,95,228)" value="{_safe(tenant.get("brand_color"))}" />
        <span class="hint">No cambia Wallet; usa Identidad de marca para los pases.</span></div>
      </div>
      <div class="field"><label for="logo_url">Logo del perfil (URL) · opcional</label>
      <input id="logo_url" name="logo_url" maxlength="300" inputmode="url" placeholder="https://" value="{_safe(tenant.get("logo_url"))}" /></div>
      <div class="actions"><button class="btn" id="settings-submit" type="submit">Guardar cambios</button></div>
      <p class="status" id="settings-status"></p>
    </form>
  </section>
<script>{_SETTINGS_JS}</script>"""
    return page_shell("Ajustes", body, account=account, active="/settings")
