'use strict';
/* =====================================================================
   INTERFAZ V2 (se conecta a la API por etapas: ver openspec/changes/v2-front-conectado)
   Etapa 2: ingreso con cuenta real y sesión. Etapa 3: bandeja, detalle e historia (js/bandeja.js). Etapa 4: registrar (js/registrar.js). Etapa 5: acciones sobre solicitudes (js/acciones.js) y panel del coordinador (js/panel.js). Etapa 6: administración técnica (js/admin.js).
   Aquí no hay reglas de negocio: la autoridad es el servidor.
   ===================================================================== */
const esc = (x) => String(x == null ? '' : x).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const ui = { tab: null, aviso: null, ocupado: false, meta: null, metaError: false, filtros: {}, sel: null, borrador: {}, duplicado: null, registrada: null, guardando: false, msgDetalle: null, sin: null, msgPanel: null, aud: null, resp: null, msgAdmin: null, informe: null };
const VISTAS = { bandeja: () => vistaBandeja(), registrar: () => vistaRegistrar(), panel: () => vistaPanel(),
  cuentas: () => vistaCuentas(), auditoria: () => vistaAuditoria(), respaldo: () => vistaRespaldo() };
const DATOS_TAB = { panel: 'sin', auditoria: 'aud', respaldo: 'resp' };   // pantallas que cargan su propia lista antes de dibujarse
function limpiarSesion() { ui.tab = null; ui.meta = null; ui.metaError = false; ui.filtros = {}; ui.sel = null; ui.borrador = {}; ui.duplicado = null; ui.registrada = null; ui.msgDetalle = null; ui.sin = null; ui.msgPanel = null; ui.aud = null; ui.resp = null; ui.msgAdmin = null; ui.informe = null; }
const TABS = {
  'agente': [['bandeja', 'Bandeja', 3], ['registrar', 'Registrar solicitud', 4]],
  'coordinador': [['bandeja', 'Bandeja', 3], ['registrar', 'Registrar solicitud', 4], ['panel', 'Panel del coordinador', 5]],
  'consulta': [['bandeja', 'Bandeja (solo consulta)', 3]],
  'administrador técnico': [['cuentas', 'Cuentas', 6], ['auditoria', 'Auditoría', 6], ['respaldo', 'Respaldo y datos', 6]]
};

function aviso(msg, tipo) { ui.aviso = { msg, tipo: tipo || 'info' }; }

function render() {
  const u = Api.usuario();
  let html = '<header class="top"><h1>Comercial Aurora · Gestión de solicitudes</h1><div class="der">' +
    (u ? '<span>' + esc(u.nombre) + ' · <b>' + esc(u.rol) + '</b></span><button class="link" data-act="salir">Cerrar sesión</button>' : '') +
    '</div></header><div class="banda trab">PILOTO ACADÉMICO · los datos viven en Supabase (plan gratuito, sin respaldo programado). Usa solo datos ficticios.</div><main>';
  if (ui.aviso) html += '<div class="aviso-msg ' + ui.aviso.tipo + '" role="status">' + esc(ui.aviso.msg) + '</div>';
  html += u ? vistaApp(u) : vistaIngreso();
  document.getElementById('app').innerHTML = html + '</main>';
  const f = document.getElementById('correo');
  if (f && !f.value) f.focus();
  if (u && VISTAS[ui.tab] && !ui.metaError) prepararVista();
}

function vistaIngreso() {
  return '<div class="card login"><h2>Ingreso</h2><p class="suave">Entra con tu correo y tu contraseña.</p>' +
    '<form data-form="ingreso" novalidate>' +
    '<label for="correo">Correo</label><input id="correo" name="correo" type="email" autocomplete="username" required>' +
    '<label for="clave">Contraseña</label><input id="clave" name="clave" type="password" autocomplete="current-password" required>' +
    '<p><button class="prim"' + (ui.ocupado ? ' disabled' : '') + '>' + (ui.ocupado ? 'Entrando…' : 'Entrar') + '</button></p></form></div>';
}

function vistaApp(u) {
  const tabs = TABS[u.rol] || [];
  if (!tabs.some((t) => t[0] === ui.tab)) ui.tab = tabs.length ? tabs[0][0] : null;
  const h = '<nav class="tabs">' + tabs.map(([k, t]) => '<button data-act="tab" data-v="' + k + '" class="' + (ui.tab === k ? 'on' : '') + '">' + esc(t) + '</button>').join('') + '</nav>';
  const actual = tabs.find((t) => t[0] === ui.tab);
  if (actual && VISTAS[actual[0]]) {
    if (!ui.meta) return h + '<div class="card"><p class="suave">' + (ui.metaError ? 'No se pudo cargar la pantalla. Pulsa de nuevo la pestaña para reintentar.' : 'Cargando…') + '</p></div>';
    if (DATOS_TAB[actual[0]] && ui[DATOS_TAB[actual[0]]] === null) return h + '<div class="card"><p class="suave">Cargando…</p></div>';
    return h + VISTAS[actual[0]]();
  }
  if (!actual) return h + '<div class="card"><p>Tu rol no tiene pantallas disponibles.</p></div>';
  return h + '<div class="card"><h2>' + esc(actual[1]) + '</h2><p class="suave">Esta pantalla se conecta a la API en la etapa ' + actual[2] +
    ' del front. Ya ingresaste con tu cuenta real.</p><p><button class="sec" data-act="comprobar">Comprobar sesión con el servidor</button></p></div>';
}

/* ---------- Eventos ---------- */
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-act]');
  if (!b) return;
  const act = b.dataset.act;
  // Las demás acciones (registro, solicitudes, panel) las atienden sus propios módulos y actualizan solo lo necesario
  if (!['tab', 'salir', 'comprobar', 'corregir-dup', 'otra', 'ver-registrada'].includes(act)) return;
  if (act === 'tab') { ui.tab = b.dataset.v; ui.aviso = null; ui.sel = null; ui.metaError = false; ui.meta = null; ui.duplicado = null; ui.registrada = null; ui.sin = null; ui.msgPanel = null; ui.msgDetalle = null; ui.aud = null; ui.resp = null; ui.msgAdmin = null; }  // al entrar se recargan personas y catálogos
  else if (act === 'salir') { Api.cerrar(); ui.aviso = null; limpiarSesion(); }
  else if (act === 'comprobar') {
    try { const y = await Api.get('/yo'); aviso('Sesión válida: ' + y.nombre + ' (' + y.rol + ').', 'ok'); }
    catch (err) { return; } // si la sesión venció, cuandoExpire ya mostró el ingreso
  }
  render();
});

document.addEventListener('submit', async (e) => {
  const f = e.target.closest('form[data-form]');
  if (!f) return;
  e.preventDefault();
  if (f.dataset.form !== 'ingreso' || ui.ocupado) return;
  const fd = new FormData(f);
  const correo = String(fd.get('correo') || '').trim();
  const clave = String(fd.get('clave') || '');
  if (!correo || !clave) { aviso('Escribe tu correo y tu contraseña.', 'error'); render(); return; }  // aviso anticipado; el servidor decide
  ui.ocupado = true; ui.aviso = null; render();
  try {
    await Api.ingresar(correo, clave);
    ui.aviso = null;
  } catch (err) {
    aviso(err.mensaje, 'error');
  }
  ui.ocupado = false; render();
});

Api.cuandoExpire((mensaje) => { aviso(mensaje, 'error'); limpiarSesion(); render(); });
render();
