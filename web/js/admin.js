'use strict';
/* =====================================================================
   ADMINISTRACIÓN TÉCNICA (etapa 6): cuentas y roles, auditoría, importación de clientes y registro de respaldos.
   Solo el administrador técnico ve estas pantallas; el servidor lo vuelve a exigir en cada llamada.
   La persona administradora no ve el contenido de las solicitudes (lo impide la base de datos).
   ===================================================================== */
const ROLES_UI = ['agente', 'coordinador', 'consulta', 'administrador técnico'];

function bloqueMsg(id, msg) { return '<div id="' + id + '" role="status">' + (msg ? '<div class="aviso-msg ' + msg.tipo + '">' + esc(msg.t) + '</div>' : '') + '</div>'; }
function mostrarMsg(id, texto, tipo) { const c = document.getElementById(id); if (c) c.innerHTML = '<div class="aviso-msg ' + tipo + '">' + esc(texto) + '</div>'; }

/* ---------- Cuentas y roles ---------- */
function vistaCuentas() {
  const lista = ui.meta.colaboradores;
  const msg = ui.msgAdmin; ui.msgAdmin = null;
  const sinCuenta = lista.filter((c) => !c.con_cuenta && c.activo);
  return bloqueMsg('msg-admin', msg) +
    '<div class="card"><h2>Personas y cuentas</h2><div class="scroll"><table class="tabla"><thead><tr><th>Persona</th><th>Identificador</th><th>Correo</th><th>Rol</th><th>Cuenta</th><th>Estado</th><th></th></tr></thead><tbody>' +
    lista.map((c) => '<tr data-id="' + esc(c.id) + '"><td>' + esc(c.nombre) + '</td><td>' + esc(c.id) + '</td><td>' + esc(c.correo || '—') + '</td>' +
      '<td style="white-space:nowrap"><select style="width:auto" aria-label="Rol de ' + esc(c.nombre) + '">' + opciones(ROLES_UI.map((r) => [r, r]), c.rol) + '</select> <button class="sec" data-act="cambiar-rol" data-v="' + esc(c.id) + '">Cambiar rol</button></td>' +
      '<td>' + (c.con_cuenta ? '<span class="chip ok">Con cuenta</span>' : '<span class="chip aviso">Sin cuenta</span>') + '</td>' +
      '<td>' + (c.activo ? '<span class="chip ok">Activa</span>' : '<span class="chip mal">Desactivada</span>') + '</td>' +
      '<td>' + (c.activo ? '<button class="pel" data-act="desactivar" data-v="' + esc(c.id) + '">Desactivar</button>' : '') + '</td></tr>').join('') +
    '</tbody></table></div><p class="suave">Desactivar quita el acceso pero no borra nada: la historia de la persona se conserva.</p></div>' +
    '<div class="dos"><div class="card"><h2>Nueva persona</h2><form data-form="nuevo-usuario" novalidate>' +
    '<label for="u-id">Identificador único de acceso</label><input id="u-id" name="id" autocomplete="off">' +
    '<label for="u-nombre">Nombre</label><input id="u-nombre" name="nombre" autocomplete="off">' +
    '<label for="u-correo">Correo</label><input id="u-correo" name="correo" type="email" autocomplete="off">' +
    '<label for="u-rol">Rol</label><select id="u-rol" name="rol">' + opciones(ROLES_UI.map((r) => [r, r]), 'agente') + '</select>' +
    '<label for="u-clave">Contraseña inicial</label><input id="u-clave" name="clave_inicial" type="password" autocomplete="new-password">' +
    '<p><button class="prim">Crear persona y cuenta</button></p></form></div>' +
    '<div class="card"><h2>Dar cuenta a una persona existente</h2>' + (sinCuenta.length ?
      '<form data-form="asignar-cuenta" novalidate><label for="c-id">Persona sin cuenta</label><select id="c-id" name="id">' + opciones(sinCuenta.map((c) => [c.id, c.nombre])) + '</select>' +
      '<label for="c-correo">Correo</label><input id="c-correo" name="correo" type="email" autocomplete="off">' +
      '<label for="c-clave">Contraseña inicial</label><input id="c-clave" name="clave_inicial" type="password" autocomplete="new-password">' +
      '<p><button class="prim">Asignar cuenta</button></p></form>' : '<p class="suave">Todas las personas activas tienen cuenta.</p>') + '</div></div>';
}

async function cambioAdmin(llamada, textoOk) {
  try { await llamada(); ui.msgAdmin = { t: textoOk, tipo: 'ok' }; ui.meta = null; ui.aud = null; render(); }
  catch (e) { if (Api.abierta()) mostrarMsg('msg-admin', e.mensaje, 'error'); }
}

document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]');
  if (!b || !['cambiar-rol', 'desactivar'].includes(b.dataset.act)) return;
  const id = encodeURIComponent(b.dataset.v);
  if (b.dataset.act === 'cambiar-rol') {
    const rol = b.closest('tr').querySelector('select').value;
    cambioAdmin(() => Api.put('/usuarios/' + id + '/rol', { rol }), 'Rol actualizado.');
  } else cambioAdmin(() => Api.post('/usuarios/' + id + '/desactivar'), 'Cuenta desactivada.');
});

document.addEventListener('submit', (e) => {
  const f = e.target.closest('form[data-form]');
  if (!f || !['nuevo-usuario', 'asignar-cuenta'].includes(f.dataset.form)) return;
  e.preventDefault();
  const d = Object.fromEntries(new FormData(f).entries());
  if (f.dataset.form === 'nuevo-usuario') cambioAdmin(() => Api.post('/usuarios', d), 'Persona y cuenta creadas.');
  else cambioAdmin(() => Api.post('/usuarios/' + encodeURIComponent(d.id || '') + '/cuenta', { correo: d.correo || '', clave_inicial: d.clave_inicial || '' }), 'Cuenta asignada.');
});

/* ---------- Auditoría ---------- */
async function cargarAud() {
  try { ui.aud = (await Api.get('/auditoria')).auditoria; }
  catch (e) { ui.aud = []; if (Api.abierta()) ui.msgAdmin = { t: e.mensaje, tipo: 'error' }; }
}

function vistaAuditoria() {
  const msg = ui.msgAdmin; ui.msgAdmin = null;
  return bloqueMsg('msg-admin', msg) + '<div class="card"><h2>Auditoría de administración</h2>' +
    '<p class="suave">Registra altas, cambios de rol, desactivaciones e importaciones (las 200 más recientes). No incluye el contenido de las solicitudes.</p>' +
    (ui.aud.length ? '<div class="scroll"><table class="tabla"><thead><tr><th>Fecha</th><th>Quién</th><th>Acción</th><th>Detalle</th></tr></thead><tbody>' +
      ui.aud.map((a) => '<tr><td>' + esc(fmt(a.fecha)) + '</td><td>' + esc(a.usuario_id) + '</td><td>' + esc(a.accion) + '</td><td>' + esc(a.detalle) + '</td></tr>').join('') + '</tbody></table></div>'
      : '<p class="suave">Todavía no hay registros.</p>') +
    '<p><button class="sec" data-act="recargar-aud">Actualizar</button></p></div>';
}

document.addEventListener('click', (e) => {
  if (e.target.closest('[data-act=recargar-aud]')) { ui.aud = null; render(); }
});

/* ---------- Respaldo y datos: importar clientes y registrar respaldos ---------- */
async function cargarResp() {
  try { ui.resp = (await Api.get('/respaldos')).respaldos; }
  catch (e) { ui.resp = []; if (Api.abierta()) ui.msgAdmin = { t: e.mensaje, tipo: 'error' }; }
}

function vistaRespaldo() {
  const msg = ui.msgAdmin; ui.msgAdmin = null;
  const inf = ui.informe;
  return bloqueMsg('msg-admin', msg) +
    '<div class="card"><h2>Importar clientes</h2><p class="suave">Archivo JSON (lista o clave «clientes») o CSV con columnas <b>id</b> y <b>nombre</b>. Usa solo datos ficticios. Hay ' + ui.meta.clientes.length + ' clientes cargados.</p>' +
    '<form data-form="importar" novalidate><label for="i-archivo">Archivo</label><input id="i-archivo" type="file" accept=".json,.csv,.txt"><p><button class="prim">Importar</button></p></form>' +
    '<div id="informe-importacion" role="status">' + (inf ? informeImportacion(inf) : '') + '</div></div>' +
    '<div class="card"><h2>Respaldos</h2><p class="suave">El respaldo es un volcado manual que hace el rol técnico; aquí se deja constancia de cada volcado o restauración. No hay respaldo programado.</p>' +
    (ui.resp.length ? '<div class="scroll"><table class="tabla"><thead><tr><th>Fecha</th><th>Tipo</th><th>Resultado</th><th>Detalle</th><th>Registró</th></tr></thead><tbody>' +
      ui.resp.map((r) => '<tr><td>' + esc(fmt(r.fecha)) + '</td><td>' + esc(r.tipo) + '</td><td><span class="chip ' + (r.resultado === 'exitoso' ? 'ok' : 'mal') + '">' + esc(r.resultado) + '</span></td><td>' + esc(r.detalle) + '</td><td>' + esc(r.usuario_id) + '</td></tr>').join('') + '</tbody></table></div>'
      : '<p class="suave">Aún no hay respaldos registrados.</p>') +
    '<h3>Registrar un respaldo</h3><form data-form="respaldo" novalidate><div class="grid">' +
    '<div><label for="r-tipo">Tipo</label><select id="r-tipo" name="tipo">' + opciones([['volcado', 'volcado'], ['restauración', 'restauración']], 'volcado') + '</select></div>' +
    '<div><label for="r-res">Resultado</label><select id="r-res" name="resultado">' + opciones([['exitoso', 'exitoso'], ['fallido', 'fallido']], 'exitoso') + '</select></div>' +
    '<div><label for="r-det">Detalle</label><input id="r-det" name="detalle"></div></div><p><button class="sec">Registrar</button></p></form></div>';
}

function informeImportacion(i) {
  return '<div class="aviso-msg ok">' + esc(i.nuevos) + ' nuevos, ' + esc(i.actualizados) + ' actualizados, ' + esc(i.rechazados.length) + ' rechazados.</div>' +
    (i.rechazados.length ? '<ul>' + i.rechazados.map((r) => '<li>Fila ' + esc(r.fila) + ': ' + esc(r.motivo) + '</li>').join('') + '</ul>' : '');
}

document.addEventListener('submit', async (e) => {
  const f = e.target.closest('form[data-form=importar]');
  if (!f) return;
  e.preventDefault();
  const archivo = f.querySelector('input[type=file]').files[0];
  if (!archivo) { mostrarMsg('msg-admin', 'Elige un archivo JSON o CSV.', 'error'); return; }
  try {
    const d = await Api.post('/clientes/importar', { texto: await archivo.text() });
    ui.informe = d; ui.meta = null; ui.resp = null; ui.msgAdmin = { t: 'Importación terminada.', tipo: 'ok' }; render();
  } catch (err) { if (Api.abierta()) mostrarMsg('msg-admin', err.mensaje, 'error'); }
});

document.addEventListener('submit', async (e) => {
  const f = e.target.closest('form[data-form=respaldo]');
  if (!f) return;
  e.preventDefault();
  try {
    await Api.post('/respaldos', Object.fromEntries(new FormData(f).entries()));
    ui.resp = null; ui.msgAdmin = { t: 'Respaldo registrado.', tipo: 'ok' }; render();
  } catch (err) { if (Api.abierta()) mostrarMsg('msg-admin', err.mensaje, 'error'); }
});
