from __future__ import annotations

"""Live tenant-brand editor built on the existing server-rendered SaaS shell."""

import json

from .saas_ui import page_shell

_CSS = """
.brand-layout { display:grid; grid-template-columns:minmax(0,1fr) minmax(320px,420px); gap:22px; align-items:start; }
.editor-stack { display:grid; gap:18px; }
.preview-panel { position:sticky; top:18px; }
.section-title { display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:10px; }
.section-title h2 { margin:0; }
.preset-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(130px,1fr)); gap:10px; }
.preset { border:0; text-align:left; padding:12px; border-radius:16px; background:var(--surface); color:var(--text); box-shadow:var(--shadow-soft); cursor:pointer; }
.preset.active { box-shadow:var(--shadow-inset),0 0 0 3px var(--primary-soft); }
.preset-swatch { display:flex; height:24px; border-radius:9px; overflow:hidden; margin-bottom:8px; }
.preset-swatch i { flex:1; }
.preset strong { display:block; font-size:13px; }
.preset small { color:var(--muted); }
.color-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:10px; }
.color-field { display:grid; gap:6px; }
.color-field label { font-size:12px; font-weight:800; }
input[type=color] { padding:5px; min-height:52px; cursor:pointer; }
.asset-grid { display:grid; grid-template-columns:repeat(2,1fr); gap:12px; }
.asset-box { border-radius:18px; background:var(--surface-raised); box-shadow:var(--shadow-inset); padding:14px; }
.asset-box strong { display:block; }
.asset-box small { display:block; min-height:36px; color:var(--muted); margin:4px 0 8px; }
.asset-box input { min-height:auto; padding:8px; font-size:12px; }
.asset-actions { display:flex; gap:7px; margin-top:9px; }
.asset-actions .btn { padding:9px 11px; font-size:12px; }
.configured { color:var(--ok); font-size:11px; font-weight:800; }
.inherited { color:var(--muted); font-size:11px; font-weight:800; }
.wallet-stage { border-radius:24px; padding:24px 16px; background:radial-gradient(circle at 50% 10%,var(--pass-glow),transparent 58%),#111319; }
.wallet-card { position:relative; overflow:hidden; border-radius:14px; color:var(--pass-fg); background:var(--pass-bg); box-shadow:0 20px 42px rgba(0,0,0,.38); min-height:370px; }
.wallet-top { position:relative; z-index:2; display:flex; justify-content:space-between; align-items:center; gap:12px; padding:15px 16px 10px; }
.wallet-brand { min-width:0; display:flex; align-items:center; gap:8px; }
.wallet-icon { width:27px; height:27px; border-radius:7px; object-fit:cover; }
.wallet-logo { width:auto; max-width:92px; height:30px; object-fit:contain; }
.wallet-logo-text { font-size:14px; font-weight:750; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.wallet-balance { text-align:right; }
.wallet-label { display:block; color:var(--pass-label); font-size:9px; font-weight:800; letter-spacing:.08em; text-transform:uppercase; }
.wallet-value { display:block; font-size:14px; font-weight:650; overflow-wrap:anywhere; }
.wallet-strip { position:relative; min-height:122px; padding:22px 16px 15px; display:flex; align-items:flex-end; }
.wallet-strip img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; opacity:.72; }
.wallet-primary { position:relative; z-index:1; font-size:24px; font-weight:800; text-shadow:0 1px 12px rgba(0,0,0,.28); }
.wallet-fields { position:relative; z-index:2; display:grid; grid-template-columns:1fr 1fr; gap:14px; padding:15px 16px; }
.wallet-thumb { width:54px; height:54px; border-radius:9px; object-fit:cover; float:right; margin:0 16px 8px 8px; }
.wallet-qr { width:92px; height:92px; margin:8px auto 16px; border:9px solid white; border-radius:8px; background:repeating-conic-gradient(#111 0 25%,#fff 0 50%) 0/12px 12px; }
.preview-meta { display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; margin-top:12px; color:var(--muted); font-size:12px; }
.contrast-ok { color:var(--ok); font-weight:800; }
.contrast-bad { color:var(--danger); font-weight:800; }
.scope-row { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.legacy-warning { border-radius:14px; padding:12px 14px; color:#7a5611; background:#fff4d8; font-size:13px; margin-bottom:14px; }
@media(max-width:900px){.brand-layout{grid-template-columns:1fr}.preview-panel{position:static;order:-1}.wallet-stage{max-width:460px;margin:auto}}
@media(max-width:540px){.color-grid,.asset-grid,.scope-row{grid-template-columns:1fr}.preset-grid{grid-template-columns:1fr 1fr}}
"""

_JS = r"""
const state = JSON.parse(JSON.stringify(data.theme));
const presetById = Object.fromEntries(data.presets.map((preset) => [preset.theme_id, preset]));
const productById = Object.fromEntries(data.products.map((product) => [product.product_id, product]));
const scopeSelect = document.getElementById("brand-scope");
const previewSelect = document.getElementById("preview-product");
const statusEl = document.getElementById("brand-status");
const logoInput = document.getElementById("logo-text");
const colorInputs = {
  background: document.getElementById("color-background"),
  foreground: document.getElementById("color-foreground"),
  label: document.getElementById("color-label"),
};
let selectedPresetId = state.preset_id;

function productLabel(product) { return product.display_name + " · " + product.pass_style; }
for (const product of data.products) {
  const option = document.createElement("option"); option.value = product.product_id; option.textContent = productLabel(product);
  previewSelect.appendChild(option);
  const scopeOption = option.cloneNode(true); scopeOption.value = product.product_id; scopeSelect.appendChild(scopeOption);
}
const preferred = data.products.find((p) => p.vertical === data.tenant_vertical && !p.product_id.startsWith("datepass_"))
  || data.products.find((p) => !p.product_id.startsWith("datepass_")) || data.products[0];
previewSelect.value = preferred.product_id;

function emptyAssets() { return { icon:false, logo:false, strip:false, thumbnail:false }; }
function scopeConfig(create = true) {
  if (scopeSelect.value === "tenant") return state;
  if (!state.product_overrides[scopeSelect.value] && create) {
    state.product_overrides[scopeSelect.value] = { preset_id:null, logo_text:null, colors:{}, assets:emptyAssets() };
  }
  return state.product_overrides[scopeSelect.value] || null;
}
function effective(productId) {
  const override = state.product_overrides[productId] || {};
  const presetId = override.preset_id || state.preset_id || "base";
  const preset = presetById[presetId] || presetById.base;
  const base = (preset.color_variants || {})[productId] || preset.colors;
  const colors = { ...base, ...(state.colors || {}), ...(override.colors || {}) };
  let logoText = state.logo_text === null || state.logo_text === undefined ? data.business_name : state.logo_text;
  if (override.logo_text !== null && override.logo_text !== undefined) logoText = override.logo_text;
  return { presetId, preset, colors, logoText };
}
function rgbToHex(value) {
  const numbers = String(value || "").match(/\d+/g);
  if (!numbers || numbers.length < 3) return "#000000";
  return "#" + numbers.slice(0,3).map((n) => Math.max(0,Math.min(255,Number(n))).toString(16).padStart(2,"0")).join("");
}
function hexToRgb(value) {
  const n = parseInt(value.slice(1),16); return `rgb(${(n>>16)&255}, ${(n>>8)&255}, ${n&255})`;
}
function luminance(rgb) {
  const values = (String(rgb).match(/\d+/g) || [0,0,0]).slice(0,3).map((n) => {
    const c = Number(n)/255; return c <= .04045 ? c/12.92 : Math.pow((c+.055)/1.055,2.4);
  });
  return .2126*values[0]+.7152*values[1]+.0722*values[2];
}
function contrast(a,b){ const values=[luminance(a),luminance(b)].sort((x,y)=>y-x); return (values[0]+.05)/(values[1]+.05); }

function renderPresets() {
  const box = document.getElementById("preset-grid"); box.replaceChildren();
  for (const preset of data.presets) {
    const button = document.createElement("button"); button.type="button"; button.className="preset"+(preset.theme_id===selectedPresetId?" active":"");
    const swatch=document.createElement("span"); swatch.className="preset-swatch";
    for (const key of ["background","foreground","label"]) { const item=document.createElement("i"); item.style.background=preset.colors[key]; swatch.appendChild(item); }
    const name=document.createElement("strong"); name.textContent=preset.display_name;
    const vertical=document.createElement("small"); vertical.textContent=preset.vertical || "universal";
    button.append(swatch,name,vertical);
    button.addEventListener("click",()=>{ const config=scopeConfig(); config.preset_id=preset.theme_id; config.colors={}; selectedPresetId=preset.theme_id; loadEditor(); });
    box.appendChild(button);
  }
}
function loadEditor() {
  const config=scopeConfig(); const productId=previewSelect.value; const resolved=effective(productId);
  selectedPresetId=config.preset_id || resolved.presetId;
  logoInput.value=config.logo_text === null || config.logo_text === undefined ? resolved.logoText : config.logo_text;
  for (const key of Object.keys(colorInputs)) colorInputs[key].value=rgbToHex((config.colors||{})[key] || resolved.colors[key]);
  document.getElementById("scope-help").textContent=scopeSelect.value==="tenant"
    ? "Se aplica a todos los pases; cada producto puede reemplazar solo lo necesario."
    : "Este nivel tiene prioridad sobre la identidad general del negocio.";
  renderPresets(); renderAssetStatus(); renderPreview();
}

logoInput.addEventListener("input",()=>{ scopeConfig().logo_text=logoInput.value.trim(); renderPreview(); });
for (const [key,input] of Object.entries(colorInputs)) input.addEventListener("input",()=>{ const config=scopeConfig(); config.colors=config.colors||{}; config.colors[key]=hexToRgb(input.value); renderPreview(); });
scopeSelect.addEventListener("change",loadEditor);
previewSelect.addEventListener("change",()=>{ if(scopeSelect.value!=="tenant") scopeSelect.value=previewSelect.value; loadEditor(); });
document.getElementById("reset-scope").addEventListener("click",()=>{
  if(scopeSelect.value==="tenant") { state.logo_text=null; state.colors={}; state.preset_id=(data.presets.find((p)=>p.vertical===data.tenant_vertical)||presetById.base).theme_id; }
  else { const assets=(state.product_overrides[scopeSelect.value]||{}).assets||emptyAssets(); state.product_overrides[scopeSelect.value]={preset_id:null,logo_text:null,colors:{},assets}; }
  loadEditor();
});

function assetUrl(filename, resolved) {
  const params=new URLSearchParams({product_id:previewSelect.value,preview_preset_id:resolved.presetId,v:String(state.version)});
  return "/api/my/branding/assets/"+encodeURIComponent(filename)+"?"+params.toString();
}
function renderPreview() {
  const product=productById[previewSelect.value]; const resolved=effective(product.product_id);
  const card=document.getElementById("wallet-card");
  card.style.setProperty("--pass-bg",resolved.colors.background); card.style.setProperty("--pass-fg",resolved.colors.foreground); card.style.setProperty("--pass-label",resolved.colors.label);
  document.getElementById("wallet-stage").style.setProperty("--pass-glow",resolved.preset.preview.page_glow);
  document.getElementById("preview-logo-text").textContent=resolved.logoText;
  const example=data.examples[product.product_id]||{}; const byLocation={};
  for(const field of product.fields){ if(example[field.key] && !byLocation[field.location]) byLocation[field.location]={label:field.label,value:example[field.key]}; }
  const primary=byLocation.primary||{label:product.display_name,value:product.display_name};
  document.getElementById("preview-primary-label").textContent=primary.label; document.getElementById("preview-primary-value").textContent=primary.value;
  const header=byLocation.header||{label:"PASE",value:product.pass_style==="coupon"?"ACTIVO":"DIGITAL"};
  document.getElementById("preview-header-label").textContent=header.label; document.getElementById("preview-header-value").textContent=header.value;
  const fields=document.getElementById("preview-fields"); fields.replaceChildren();
  for(const location of ["secondary","auxiliary"]){ const field=byLocation[location]; if(!field) continue; const wrap=document.createElement("div"); const label=document.createElement("span"); label.className="wallet-label"; label.textContent=field.label; const value=document.createElement("span"); value.className="wallet-value"; value.textContent=field.value; wrap.append(label,value); fields.appendChild(wrap); }
  const style=product.pass_style; const strip=document.getElementById("preview-strip"); strip.hidden=!(["storeCard","coupon","eventTicket"].includes(style));
  const stripName=style==="eventTicket"?"strip-event@2x.png":"strip-store@2x.png"; const stripImg=document.getElementById("preview-strip-img"); stripImg.src=assetUrl(stripName,resolved); stripImg.onerror=()=>{stripImg.style.display="none"}; stripImg.onload=()=>{stripImg.style.display="block"};
  for(const [id,file] of [["preview-logo","logo@2x.png"],["preview-icon","icon@2x.png"],["preview-thumb","thumbnail@2x.png"]]){ const image=document.getElementById(id); image.src=assetUrl(file,resolved); image.onerror=()=>{image.style.display="none"}; image.onload=()=>{image.style.display="block"}; }
  document.getElementById("preview-thumb").hidden=style!=="generic";
  document.getElementById("preview-style").textContent=style+" · preset "+resolved.preset.display_name;
  const valueRatio=contrast(resolved.colors.background,resolved.colors.foreground); const labelRatio=contrast(resolved.colors.background,resolved.colors.label);
  const contrastEl=document.getElementById("preview-contrast"); const ok=valueRatio>=3&&labelRatio>=2; contrastEl.className=ok?"contrast-ok":"contrast-bad"; contrastEl.textContent=ok?`Contraste legible (${valueRatio.toFixed(1)} / ${labelRatio.toFixed(1)})`:`Contraste insuficiente (${valueRatio.toFixed(1)} / ${labelRatio.toFixed(1)})`;
}

function currentAssetFlags(){ const config=scopeConfig(false); return (config&&config.assets)||emptyAssets(); }
function renderAssetStatus(){ const flags=currentAssetFlags(); for(const kind of ["icon","logo","strip","thumbnail"]){ const badge=document.getElementById("asset-status-"+kind); badge.className=flags[kind]?"configured":"inherited"; badge.textContent=flags[kind]?"Personalizado":"Hereda del preset"; } }
function setStatus(message,error=false){ statusEl.textContent=message; statusEl.className=error?"status error":"status"; }
function detailMessage(payload,status){ const detail=payload&&payload.detail; if(typeof detail==="string") return detail; if(Array.isArray(detail)) return detail.map((x)=>x.msg).join(" · "); return "No se pudo completar (HTTP "+status+")"; }
function adopt(payload){ Object.keys(state).forEach((key)=>delete state[key]); Object.assign(state,JSON.parse(JSON.stringify(payload.theme))); data.theme=payload.theme; loadEditor(); }

document.getElementById("branding-form").addEventListener("submit",async(event)=>{
  event.preventDefault(); setStatus("Guardando identidad...");
  const overrides={}; for(const [id,scope] of Object.entries(state.product_overrides||{})){ overrides[id]={preset_id:scope.preset_id??null,logo_text:scope.logo_text??null,colors:scope.colors||{}}; }
  const body={version:state.version,preset_id:state.preset_id,logo_text:state.logo_text??null,colors:state.colors||{},product_overrides:overrides};
  const response=await fetch("/api/my/branding",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}); const payload=await response.json().catch(()=>({}));
  if(!response.ok){setStatus(detailMessage(payload,response.status),true);return;} adopt(payload); setStatus("Identidad guardada. Se aplicará a los próximos pases.");
});

for(const kind of ["icon","logo","strip","thumbnail"]){
  document.getElementById("upload-"+kind).addEventListener("click",async()=>{ const input=document.getElementById("file-"+kind); if(!input.files.length){setStatus("Selecciona una imagen primero.",true);return;} const form=new FormData(); form.append("file",input.files[0]); form.append("expected_version",String(state.version)); form.append("product_id",scopeSelect.value==="tenant"?"":scopeSelect.value); setStatus("Procesando "+kind+"..."); const response=await fetch("/api/my/branding/assets/"+kind,{method:"POST",body:form}); const payload=await response.json().catch(()=>({})); if(!response.ok){setStatus(detailMessage(payload,response.status),true);return;} input.value=""; adopt(payload); setStatus("Asset normalizado y guardado."); });
  document.getElementById("delete-"+kind).addEventListener("click",async()=>{ const params=new URLSearchParams({expected_version:String(state.version),product_id:scopeSelect.value==="tenant"?"":scopeSelect.value}); const response=await fetch("/api/my/branding/assets/"+kind+"?"+params.toString(),{method:"DELETE"}); const payload=await response.json().catch(()=>({})); if(!response.ok){setStatus(detailMessage(payload,response.status),true);return;} adopt(payload); setStatus("Asset retirado; vuelve a heredarse del preset."); });
}
loadEditor();
"""


def branding_page(account: dict, payload: dict) -> str:
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    legacy_warning = (
        '<p class="legacy-warning">Tu cuenta tenía un logo por URL. Por seguridad y consistencia del .pkpass no se descarga automáticamente; súbelo aquí como archivo.</p>'
        if payload["theme"].get("legacy_logo_url")
        else ""
    )
    body = f"""
  <h1>Identidad de marca</h1>
  <p class="lead">Define una base para tu negocio y ajustes precisos por tipo de pase. Apple conserva el control del layout final; aquí editas lo que Wallet sí permite.</p>
  {legacy_warning}
  <div class="brand-layout">
    <form class="editor-stack" id="branding-form">
      <section class="card">
        <div class="section-title"><h2>Alcance</h2><button class="btn ghost slim" id="reset-scope" type="button">Restablecer nivel</button></div>
        <div class="scope-row">
          <div class="field"><label for="brand-scope">Editar identidad</label><select id="brand-scope"><option value="tenant">General del negocio</option></select></div>
          <div class="field"><label for="preview-product">Vista previa de</label><select id="preview-product"></select></div>
        </div>
        <p class="hint" id="scope-help"></p>
      </section>
      <section class="card">
        <h2>Preset de partida</h2><p class="hint">Los presets respetan cada vertical y funcionan como fallback seguro si falta un asset.</p>
        <div class="preset-grid" id="preset-grid"></div>
      </section>
      <section class="card">
        <h2>Logo y colores</h2>
        <div class="field"><label for="logo-text">Texto junto al logo</label><input id="logo-text" maxlength="40" placeholder="Nombre corto de la marca" /></div>
        <div class="color-grid">
          <div class="color-field"><label for="color-background">Fondo</label><input id="color-background" type="color" /></div>
          <div class="color-field"><label for="color-foreground">Texto</label><input id="color-foreground" type="color" /></div>
          <div class="color-field"><label for="color-label">Etiquetas</label><input id="color-label" type="color" /></div>
        </div>
      </section>
      <section class="card">
        <h2>Assets del pase</h2><p class="hint">Acepta PNG, JPEG o WebP hasta 8 MB. DatePASS recorta, normaliza a PNG y genera automáticamente original, @2x y @3x.</p>
        <div class="asset-grid">
          <div class="asset-box"><strong>Icon</strong><span id="asset-status-icon"></span><small>Cuadrado, mínimo 58×58. Se muestra también en Mail y notificaciones.</small><input id="file-icon" type="file" accept="image/png,image/jpeg,image/webp" /><div class="asset-actions"><button class="btn slim" id="upload-icon" type="button">Subir</button><button class="btn ghost slim" id="delete-icon" type="button">Heredar</button></div></div>
          <div class="asset-box"><strong>Logo</strong><span id="asset-status-logo"></span><small>Transparente, mínimo 160×50. Se adapta sin deformarse.</small><input id="file-logo" type="file" accept="image/png,image/jpeg,image/webp" /><div class="asset-actions"><button class="btn slim" id="upload-logo" type="button">Subir</button><button class="btn ghost slim" id="delete-logo" type="button">Heredar</button></div></div>
          <div class="asset-box"><strong>Strip</strong><span id="asset-status-strip"></span><small>Horizontal, mínimo 750×196. Se generan variantes store y event.</small><input id="file-strip" type="file" accept="image/png,image/jpeg,image/webp" /><div class="asset-actions"><button class="btn slim" id="upload-strip" type="button">Subir</button><button class="btn ghost slim" id="delete-strip" type="button">Heredar</button></div></div>
          <div class="asset-box"><strong>Thumbnail</strong><span id="asset-status-thumbnail"></span><small>Cuadrado, mínimo 180×180. Útil en boletos y pases genéricos.</small><input id="file-thumbnail" type="file" accept="image/png,image/jpeg,image/webp" /><div class="asset-actions"><button class="btn slim" id="upload-thumbnail" type="button">Subir</button><button class="btn ghost slim" id="delete-thumbnail" type="button">Heredar</button></div></div>
        </div>
      </section>
      <button class="btn" type="submit">Guardar identidad</button><p class="status" id="brand-status"></p>
    </form>
    <aside class="card preview-panel">
      <div class="section-title"><h2>Preview en vivo</h2><span class="badge">aproximado</span></div>
      <div class="wallet-stage" id="wallet-stage"><div class="wallet-card" id="wallet-card">
        <div class="wallet-top"><div class="wallet-brand"><img class="wallet-icon" id="preview-icon" alt="" /><img class="wallet-logo" id="preview-logo" alt="Logo" /><span class="wallet-logo-text" id="preview-logo-text"></span></div><div class="wallet-balance"><span class="wallet-label" id="preview-header-label"></span><span class="wallet-value" id="preview-header-value"></span></div></div>
        <img class="wallet-thumb" id="preview-thumb" alt="Thumbnail" />
        <div class="wallet-strip" id="preview-strip"><img id="preview-strip-img" alt="" /><div class="wallet-primary"><span class="wallet-label" id="preview-primary-label"></span><span id="preview-primary-value"></span></div></div>
        <div class="wallet-fields" id="preview-fields"></div><div class="wallet-qr" aria-label="Código QR de muestra"></div>
      </div></div>
      <div class="preview-meta"><span id="preview-style"></span><span id="preview-contrast"></span></div>
      <p class="hint">El iPhone decide tipografía, espaciado y truncamiento. El `.pkpass` real usa exactamente los colores y assets normalizados que guardes.</p>
    </aside>
  </div>
  <script>const data={data};</script><script>{_JS}</script>"""
    return page_shell("Identidad de marca", body, account=account, active="/branding", extra_head=f"<style>{_CSS}</style>")
