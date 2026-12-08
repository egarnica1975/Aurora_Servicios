'use strict';
/* =====================================================================
   INTERFAZ
   ===================================================================== */
const esc = (x) => String(x == null ? '' : x).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = (isoStr) => (isoStr ? new Date(isoStr).toLocaleString('es-CO', { dateStyle: 'short', timeStyle: 'short' }) : '');
const pad2 = (n) => String(n).padStart(2, '0');
const aInputLocal = (d) => d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + 'T' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());

const ambientes = { capacitacion: semillaCapacitacion(), trabajo: Negocio.nuevaBase('trabajo') };
const ui = { ambiente: 'capacitacion', usuarioId: null, tab: 'bandeja', filtros: {}, sel: null, aviso: null, sucio: false, borrador: null };
const db = () => ambientes[ui.ambiente];
const usuario = () => Negocio.col(db(), ui.usuarioId);
const TABS = {
  'agente': [['bandeja', 'Bandeja'], ['registrar', 'Registrar solicitud']],
  'coordinador': [['bandeja', 'Bandeja'], ['registrar', 'Registrar solicitud'], ['panel', 'Panel del coordinador']],
  'consulta': [['bandeja', 'Bandeja (solo consulta)']],
  'administrador técnico': [['cuentas', 'Cuentas'], ['auditoria', 'Auditoría'], ['respaldo', 'Respaldo y datos']]
};

function aviso(msg, tipo) { ui.aviso = { msg, tipo: tipo || 'info' }; }
function mutado() { ui.sucio = true; }
window.addEventListener('beforeunload', (e) => { if (ui.sucio) { e.preventDefault(); e.returnValue = ''; } });

function dialogo(titulo, cuerpo, botones) {
  return new Promise((res) => {
    const d = document.getElementById('dlg');
    d.innerHTML = '<form method="dialog"><h3>' + esc(titulo) + '</h3><p>' + cuerpo + '</p><div class="fila fin">' +
      botones.map((b) => '<button class="' + (b.clase || 'sec') + '" value="' + esc(b.valor) + '">' + esc(b.texto) + '</button>').join('') + '</div></form>';
    d.onclose = () => res(d.returnValue);
    d.showModal();
  });
}
function descargar(nombre, texto) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([texto], { type: 'application/json' }));
  a.download = nombre; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
const opciones = (lista, sel, vacio) => (vacio ? '<option value="">' + esc(vacio) + '</option>' : '') +
  lista.map(([v, t]) => '<option value="' + esc(v) + '"' + (v === sel ? ' selected' : '') + '>' + esc(t) + '</option>').join('');
const responsables = (soloActivos) => db().colaboradores.filter((c) => Negocio.puedeSerResponsable(c) && !(soloActivos && c.ausente));

/* ---------- Render principal ---------- */
function render() {
  const app = document.getElementById('app');
  const amb = ui.ambiente === 'capacitacion';
  const u = usuario();
  let html = '<header class="top"><h1>Comercial Aurora · Gestión de solicitudes (V1)</h1><div class="der">' +
    (u ? '<span>' + esc(u.nombre) + ' · <b>' + esc(u.rol) + '</b></span><button class="link" data-act="salir">Cambiar usuario</button>' : '') +
    '<button class="link" data-act="ambiente">Ir a ambiente de ' + (amb ? 'trabajo' : 'capacitación') + '</button></div></header>' +
    '<div class="banda ' + (amb ? 'cap' : 'trab') + '">' + (amb ? 'AMBIENTE DE CAPACITACIÓN · solo registros ficticios; nada de lo que hagas aquí llega a los datos de trabajo.'
      : 'AMBIENTE DE TRABAJO · la V1 no tiene contraseñas ni respaldo programado: no cargues datos reales de clientes.') + '</div><main>';
  if (ui.aviso) html += '<div class="aviso-msg ' + ui.aviso.tipo + '" role="status">' + esc(ui.aviso.msg) + '</div>';
  html += !u ? vistaIngreso() : vistaApp(u);
  app.innerHTML = html + '</main>';
  if (u && ui.tab === 'bandeja' && u.rol !== 'administrador técnico') actualizarTabla();
}
function vistaIngreso() {
  const d = db();
  if (!d.colaboradores.length) {
    return '<div class="card login"><h2>Crear la cuenta del administrador técnico</h2><p class="suave">Este ambiente aún no tiene cuentas. El administrador técnico crea después las demás.</p>' +
      '<form data-form="admin-inicial"><label>Nombre de la persona</label><input name="nombre" required><label>Identificador único de acceso</label><input name="id" required><p><button class="prim">Crear cuenta</button></p></form></div>';
  }
  return '<div class="card login"><h2>Ingreso</h2><p class="suave">Selecciona tu cuenta. En la V1 no hay contraseña: es una simulación para probar los flujos.</p>' +
    '<form data-form="ingreso"><label for="uid">Persona</label><select id="uid" name="uid">' +
    opciones(d.colaboradores.map((c) => [c.id, c.nombre + ' — ' + c.rol])) + '</select><p><button class="prim">Entrar</button></p></form></div>';
}
function vistaApp(u) {
  const tabs = TABS[u.rol];
  if (!tabs.some((t) => t[0] === ui.tab)) ui.tab = tabs[0][0];
  let h = '<nav class="tabs">' + tabs.map(([k, t]) => '<button data-act="tab" data-v="' + k + '" class="' + (ui.tab === k ? 'on' : '') + '">' + esc(t) + '</button>').join('') + '</nav>';
  const v = { bandeja: vistaBandeja, registrar: vistaRegistrar, panel: vistaPanel, cuentas: vistaCuentas, auditoria: vistaAuditoria, respaldo: vistaRespaldo }[ui.tab];
  return h + v(u);
}

/* ---------- Bandeja y detalle ---------- */
function vistaBandeja(u) {
  const f = ui.filtros;
  return '<div class="dos"><div><div class="card"><h2>Solicitudes</h2><div class="grid" data-filtros>' +
    '<div><label>Referencia</label><input data-f="ref" value="' + esc(f.ref) + '" placeholder="SOL-2026-…"></div>' +
    '<div><label>Cliente</label><input data-f="cliente" value="' + esc(f.cliente) + '"></div>' +
    '<div><label>Pedido</label><input data-f="pedido" value="' + esc(f.pedido) + '" placeholder="PED1048"></div>' +
    '<div><label>Responsable</label><select data-f="responsableId">' + opciones(db().colaboradores.filter((c) => Negocio.puedeSerResponsable(c)).map((c) => [c.id, c.nombre]), f.responsableId, 'Todos') + '</select></div>' +
    '<div><label>Estado</label><select data-f="estado">' + opciones(ESTADOS.concat(['Anulada']).map((e) => [e, e]), f.estado, 'Todos') + '</select></div>' +
    '<div><label>Recibida desde</label><input type="date" data-f="desde" value="' + esc(f.desde) + '"></div>' +
    '<div><label>Recibida hasta</label><input type="date" data-f="hasta" value="' + esc(f.hasta) + '"></div></div>' +
    '<p class="suave" id="conteo"></p><div class="scroll" id="tabla"></div></div></div><div id="detalle">' + vistaDetalle(u) + '</div></div>';
}
function actualizarTabla() {
  const d = db();
  const lista = Negocio.buscar(d, ui.filtros);
  const anuladas = d.solicitudes.filter((s) => s.anulada).length;
  const c = document.getElementById('conteo'), t = document.getElementById('tabla');
  if (!c || !t) return;
  c.textContent = lista.length + ' de ' + d.solicitudes.length + ' solicitudes registradas (incluye ' + anuladas + ' anuladas; las anuladas cuentan en la cobertura de registro).';
  t.innerHTML = '<table class="tabla"><thead><tr><th>Referencia</th><th>Cliente</th><th>Pedido</th><th>Asunto</th><th>Canal</th><th>Estado</th><th>Responsable</th><th>Recibida</th></tr></thead><tbody>' +
    (lista.length ? lista.map((s) => {
      const r = Negocio.col(d, s.responsableId);
      return '<tr data-id="' + esc(s.id) + '" class="' + (ui.sel === s.id ? 'sel' : '') + '"><td>' + esc(s.ref) + '</td><td>' + esc(Negocio.nombreCli(d, s.clienteId)) + '</td><td>' + esc(s.pedido || '—') +
        '</td><td>' + esc(s.asunto) + '</td><td>' + esc(s.canal) + '</td><td>' + (s.anulada ? '<span class="chip mal">Anulada</span>' : '<span class="chip">' + esc(s.estado) + '</span>') +
        '</td><td>' + esc(r ? r.nombre : '') + (r && r.ausente && !s.anulada ? ' <span class="chip aviso">sin responsable activo</span>' : '') + '</td><td>' + esc(fmt(s.fechaRecepcion)) + '</td></tr>';
    }).join('') : '<tr><td colspan="8" class="suave">No hay solicitudes con esos filtros.</td></tr>') + '</tbody></table>';
}
function vistaDetalle(u) {
  const d = db();
  const s = ui.sel && Negocio.sol(d, ui.sel);
  if (!s) return '<div class="card"><h2>Detalle</h2><p class="suave">Elige una solicitud de la bandeja para ver su historia y actuar sobre ella.</p></div>';
  const r = Negocio.col(d, s.responsableId);
  const sinActivo = r && r.ausente && !s.anulada;
  let h = '<div class="card"><h2>' + esc(s.ref) + (s.anulada ? ' <span class="chip mal">Anulada</span>' : ' <span class="chip">' + esc(s.estado) + '</span>') + '</h2><dl class="kv">' +
    '<dt>Cliente</dt><dd>' + esc(Negocio.nombreCli(d, s.clienteId)) + '</dd>' +
    '<dt>Contacto</dt><dd>' + (s.contacto ? esc(s.contacto.nombre + ' · ' + s.contacto.medio) : '—') + '</dd>' +
    '<dt>Pedido</dt><dd>' + esc(s.pedido || '— (sin pedido)') + '</dd><dt>Asunto</dt><dd>' + esc(s.asunto) + '</dd><dt>Canal</dt><dd>' + esc(s.canal) + '</dd>' +
    '<dt>Responsable</dt><dd>' + esc(r ? r.nombre : '') + (sinActivo ? ' <span class="chip aviso">sin responsable activo</span>' : '') + '</dd>' +
    '<dt>Recibida</dt><dd>' + esc(fmt(s.fechaRecepcion)) + '</dd><dt>Registrada</dt><dd>' + esc(fmt(s.fechaRegistro)) + '</dd>' +
    (s.anulada ? '<dt>Motivo de anulación</dt><dd>' + esc(s.motivoAnulacion) + '</dd>' : '') + '</dl>';
  if (u.rol === 'consulta') h += '<p class="suave">Tu rol es de consulta: puedes ver, no modificar.</p>';
  if (Negocio.puedeEditar(u, s)) {
    h += '<h3>Actualizar</h3><form data-form="editar"><div class="grid"><div><label>Estado</label><select name="estado">' + opciones(ESTADOS.map((e) => [e, e]), s.estado) + '</select></div>' +
      '<div><label>Canal</label><select name="canal">' + opciones(CANALES.map((e) => [e, e]), s.canal) + '</select></div>' +
      '<div><label>Pedido</label><input name="pedido" value="' + esc(s.pedido) + '"></div>' +
      '<div><label>Cliente</label><select name="clienteId">' + opciones(d.clientes.map((c) => [c.id, c.nombre]), s.clienteId) + '</select></div></div>' +
      '<label>Asunto</label><input name="asunto" value="' + esc(s.asunto) + '"><p><button class="prim">Guardar cambios</button></p></form>';
  }
  if (u.rol === 'coordinador' && !s.anulada) {
    h += '<h3>Reasignar</h3><form data-form="reasignar"><label>Nuevo responsable</label><select name="nuevo">' +
      opciones(responsables(true).filter((c) => c.id !== s.responsableId).map((c) => [c.id, c.nombre])) + '</select><label>Motivo (obligatorio)</label><input name="motivo"><p><button class="sec">Reasignar</button></p></form>' +
      '<h3>Anular</h3><form data-form="anular"><label>Motivo (obligatorio)</label><input name="motivo"><p><button class="pel">Anular solicitud</button></p></form>';
  }
  if (u.rol === 'agente' && !s.anulada && s.responsableId !== u.id) {
    h += sinActivo ? '<h3>Asumir</h3><p class="suave">Esta solicitud no tiene responsable activo.</p><p><button class="prim" data-act="asumir">Asumir la solicitud</button></p>'
      : '<h3>Reasignar</h3><p class="suave">El responsable actual está activo: la reasignación la hace el coordinador.</p><p><button class="sec" data-act="intentar-reasignar">Intentar reasignar</button></p>';
  }
  h += '<h3>Línea de tiempo</h3><ul class="linea">' + Negocio.lineaDeTiempo(d, s.id).map((c) =>
    '<li><span class="cuando">' + esc(fmt(c.fecha)) + ' · ' + esc(Negocio.nombreCol(d, c.usuarioId)) + '</span><br>' +
    (c.campo === 'registro' ? esc(c.nuevo) : '<b>' + esc(c.campo) + '</b>: ' + esc(c.anterior) + ' → ' + esc(c.nuevo)) + (c.motivo ? '<br><i>Motivo: ' + esc(c.motivo) + '</i>' : '') + '</li>').join('') + '</ul></div>';
  return h;
}

/* ---------- Registro ---------- */
function vistaRegistrar(u) {
  const d = db();
  const b = ui.borrador || {};
  const resp = u.rol === 'agente' ? [u] : responsables(true);
  const v = (k) => esc(b[k] || '');
  return '<div class="card"><h2>Registrar solicitud</h2><p class="suave">Se registra en una sola acción. Obligatorios: cliente, asunto, canal, fecha de recepción y responsable.</p>' +
    (d.clientes.length ? '' : '<p class="aviso-msg error">El directorio de clientes está vacío; el administrador técnico debe importarlo.</p>') +
    '<form data-form="registrar" novalidate><div class="grid"><div><label>Cliente *</label><select name="clienteId">' + opciones(d.clientes.map((c) => [c.id, c.nombre]), b.clienteId, 'Elige un cliente') + '</select></div>' +
    '<div><label>Pedido (opcional)</label><input name="pedido" placeholder="PED1048" value="' + v('pedido') + '"></div>' +
    '<div><label>Canal *</label><select name="canal">' + opciones(CANALES.map((c) => [c, c]), b.canal, 'Elige un canal') + '</select></div>' +
    '<div><label>Fecha y hora de recepción *</label><input type="datetime-local" name="fechaRecepcion" value="' + esc(b.fechaRecepcion || aInputLocal(new Date())) + '"></div>' +
    '<div><label>Responsable *</label><select name="responsableId">' + opciones(resp.map((c) => [c.id, c.nombre]), u.rol === 'agente' ? u.id : b.responsableId, u.rol === 'agente' ? '' : 'Elige un responsable') + '</select></div></div>' +
    '<label>Asunto *</label><input name="asunto" value="' + v('asunto') + '"><h3>Contacto (solo nombre y un medio)</h3><div class="grid"><div><label>Nombre</label><input name="contactoNombre" value="' + v('contactoNombre') + '"></div>' +
    '<div><label>Teléfono o correo</label><input name="contactoMedio" value="' + v('contactoMedio') + '"></div></div><p><button class="prim">Guardar solicitud</button></p></form></div>';
}

/* ---------- Panel del coordinador ---------- */
function vistaPanel() {
  const d = db();
  const sin = Negocio.sinResponsableActivo(d);
  return '<div class="card"><h2>Colaboradores</h2><table class="tabla"><thead><tr><th>Persona</th><th>Rol</th><th>Situación</th><th></th></tr></thead><tbody>' +
    d.colaboradores.filter(Negocio.puedeSerResponsable).map((c) => '<tr><td>' + esc(c.nombre) + '</td><td>' + esc(c.rol) + '</td><td>' + (c.ausente ? '<span class="chip aviso">Ausente</span>' : '<span class="chip ok">Presente</span>') +
      '</td><td><button class="sec" data-act="ausencia" data-v="' + esc(c.id) + '" data-aus="' + (c.ausente ? '0' : '1') + '">' + (c.ausente ? 'Marcar presente' : 'Marcar ausente') + '</button></td></tr>').join('') + '</tbody></table></div>' +
    '<div class="card"><h2>Solicitudes sin responsable activo (' + sin.length + ')</h2>' + (sin.length ?
      '<form data-form="lote"><div class="scroll"><table class="tabla"><thead><tr><th></th><th>Referencia</th><th>Cliente</th><th>Asunto</th><th>Responsable ausente</th></tr></thead><tbody>' +
      sin.map((s) => '<tr><td><input type="checkbox" name="ids" value="' + esc(s.id) + '" checked style="width:auto"></td><td>' + esc(s.ref) + '</td><td>' + esc(Negocio.nombreCli(d, s.clienteId)) + '</td><td>' + esc(s.asunto) + '</td><td>' + esc(Negocio.nombreCol(d, s.responsableId)) + '</td></tr>').join('') +
      '</tbody></table></div><div class="grid"><div><label>Nuevo responsable</label><select name="nuevo">' + opciones(responsables(true).map((c) => [c.id, c.nombre])) + '</select></div>' +
      '<div><label>Motivo único (obligatorio)</label><input name="motivo"></div></div><p><button class="prim">Reasignar las seleccionadas</button></p></form>'
      : '<p class="suave">No hay solicitudes sin responsable activo.</p>') + '</div>';
}

/* ---------- Administración ---------- */
function vistaCuentas() {
  const d = db();
  return '<div class="card"><h2>Cuentas</h2><table class="tabla"><thead><tr><th>Identificador</th><th>Persona</th><th>Rol</th><th>Cambiar rol</th></tr></thead><tbody>' +
    d.colaboradores.map((c) => '<tr><td>' + esc(c.id) + '</td><td>' + esc(c.nombre) + '</td><td>' + esc(c.rol) + '</td><td><form data-form="rol" class="fila"><input type="hidden" name="id" value="' + esc(c.id) + '"><select name="rol" style="width:auto">' +
      opciones(ROLES.map((r) => [r, r]), c.rol) + '</select><button class="sec">Aplicar</button></form></td></tr>').join('') + '</tbody></table></div>' +
    '<div class="card"><h2>Nueva cuenta</h2><p class="suave">Una cuenta por persona; no se permiten cuentas compartidas.</p><form data-form="usuario"><div class="grid"><div><label>Nombre de la persona</label><input name="nombre"></div>' +
    '<div><label>Identificador único de acceso</label><input name="id"></div><div><label>Rol</label><select name="rol">' + opciones(ROLES.map((r) => [r, r])) + '</select></div></div><p><button class="prim">Crear cuenta</button></p></form></div>';
}
function vistaAuditoria() {
  const d = db();
  return '<div class="card"><h2>Registro de auditoría</h2><p class="suave">Ingresos y acciones administrativas. En la V1 no existe ingreso fallido porque no hay contraseñas.</p><div class="scroll"><table class="tabla"><thead><tr><th>Fecha</th><th>Persona</th><th>Acción</th><th>Detalle</th></tr></thead><tbody>' +
    (d.auditoria.length ? d.auditoria.slice().reverse().map((a) => '<tr><td>' + esc(fmt(a.fecha)) + '</td><td>' + esc(Negocio.nombreCol(d, a.usuarioId)) + '</td><td>' + esc(a.accion) + '</td><td>' + esc(a.detalle) + '</td></tr>').join('')
      : '<tr><td colspan="4" class="suave">Sin registros todavía.</td></tr>') + '</tbody></table></div></div>';
}
function vistaRespaldo() {
  const d = db();
  const ult = d.respaldos.slice().reverse().find((r) => r.tipo === 'prueba de recuperación');
  return '<div class="card"><h2>Respaldo manual</h2><p class="suave">La V1 no genera respaldos programados: el respaldo es esta exportación manual a JSON. Como administrador técnico no ves el contenido de las solicitudes, solo sus conteos: <b>' +
    d.solicitudes.length + ' solicitudes, ' + d.cambios.length + ' cambios, ' + d.clientes.length + ' clientes</b>.</p><div class="fila"><button class="prim" data-act="exportar">Exportar respaldo</button></div>' +
    '<h3>Importar o probar un respaldo</h3><div class="grid"><div><label>Importar respaldo (reemplaza los datos de este ambiente)</label><input type="file" accept=".json" data-file="importar"></div>' +
    '<div><label>Probar recuperación (compara conteos sin reemplazar nada)</label><input type="file" accept=".json" data-file="probar"></div>' +
    '<div><label>Importar directorio de clientes (CSV o JSON con id y nombre)</label><input type="file" accept=".csv,.json" data-file="clientes"></div></div></div>' +
    '<div class="card"><h2>Procedimiento de recuperación</h2><ol><li>El administrador técnico exporta un respaldo y lo guarda fuera de este equipo.</li><li>Para probarlo, elige «Probar recuperación» con ese archivo: la aplicación lo lee aparte y compara el número de solicitudes y de cambios.</li>' +
    '<li>Para restaurar, elige «Importar respaldo»; reemplaza los datos del ambiente actual.</li><li>Responsables: administrador técnico (proveedor) y coordinador. Frecuencia y tiempo máximo de recuperación: <b>[por definir]</b>.</li></ol>' +
    '<p>Última prueba de recuperación: ' + (ult ? '<b>' + esc(ult.resultado) + '</b> · ' + esc(fmt(ult.fecha)) + ' · ' + esc(ult.detalle) : '<span class="chip aviso">Aún no hay una prueba registrada</span>') + '</p></div>' +
    '<div class="card"><h2>Registro de respaldos</h2><table class="tabla"><thead><tr><th>Fecha</th><th>Tipo</th><th>Resultado</th><th>Detalle</th></tr></thead><tbody>' +
    (d.respaldos.length ? d.respaldos.slice().reverse().map((r) => '<tr><td>' + esc(fmt(r.fecha)) + '</td><td>' + esc(r.tipo) + '</td><td>' + esc(r.resultado) + '</td><td>' + esc(r.detalle) + '</td></tr>').join('') : '<tr><td colspan="4" class="suave">Sin registros todavía.</td></tr>') + '</tbody></table></div>';
}

/* ---------- Eventos ---------- */
const app = document.getElementById('app');
const val = (fd, k) => (fd.get(k) == null ? '' : String(fd.get(k)));

app.addEventListener('click', async (e) => {
  const fila = e.target.closest('tr[data-id]');
  if (fila && !e.target.closest('button')) { ui.sel = fila.dataset.id; ui.aviso = null; render(); return; }
  const b = e.target.closest('[data-act]');
  if (!b) return;
  const act = b.dataset.act, u = usuario(), ahora = new Date();
  ui.aviso = null;
  if (act === 'tab') { ui.tab = b.dataset.v; }
  else if (act === 'ambiente') { ui.ambiente = ui.ambiente === 'capacitacion' ? 'trabajo' : 'capacitacion'; ui.usuarioId = null; ui.sel = null; ui.borrador = null; ui.tab = 'bandeja'; }
  else if (act === 'salir') { ui.usuarioId = null; ui.sel = null; ui.borrador = null; }
  else if (act === 'asumir') { const r = Negocio.asumir(db(), u, ui.sel, ahora); aviso(r.ok ? 'Solicitud asumida.' : r.error, r.ok ? 'ok' : 'error'); if (r.ok) mutado(); }
  else if (act === 'intentar-reasignar') { const r = Negocio.reasignar(db(), u, ui.sel, u.id, 'intento', ahora); aviso(r.error, 'error'); }
  else if (act === 'ausencia') {
    const r = Negocio.marcarAusencia(db(), u, b.dataset.v, b.dataset.aus === '1', ahora);
    if (r.ok) { mutado(); aviso(b.dataset.aus === '1' ? 'Marcada como ausente. Sus solicitudes abiertas figuran ahora como «sin responsable activo»: ' + r.sinResponsable.length + '.' : 'Marcada como presente.', 'ok'); } else aviso(r.error, 'error');
  }
  else if (act === 'exportar') {
    const r = Negocio.exportar(db(), u, ahora);
    if (r.ok) { const n = ahora; descargar('aurora-solicitudes-' + ui.ambiente + '-' + n.getFullYear() + pad2(n.getMonth() + 1) + pad2(n.getDate()) + '-' + pad2(n.getHours()) + pad2(n.getMinutes()) + '.json', r.texto); ui.sucio = false; aviso('Respaldo exportado y registrado.', 'ok'); } else aviso(r.error, 'error');
  }
  render();
});

app.addEventListener('input', (e) => {
  const f = e.target.dataset && e.target.dataset.f;
  if (f) { ui.filtros[f] = e.target.value; actualizarTabla(); }
});
app.addEventListener('change', (e) => {
  const f = e.target.dataset && e.target.dataset.f;
  if (f) { ui.filtros[f] = e.target.value; actualizarTabla(); return; }
  const fa = e.target.dataset && e.target.dataset.file;
  if (fa && e.target.files[0]) manejarArchivo(fa, e.target.files[0]);
});
async function manejarArchivo(tipo, archivo) {
  const texto = await archivo.text(), u = usuario(), ahora = new Date();
  if (tipo === 'importar') {
    const ok = await dialogo('Importar respaldo', 'Esto reemplaza los datos del ambiente actual por los del archivo. ¿Continuar?', [{ texto: 'Cancelar', valor: 'no' }, { texto: 'Importar', valor: 'si', clase: 'pel' }]);
    if (ok !== 'si') return;
    const r = Negocio.importarRespaldo(db(), u, texto, ahora);
    if (r.ok) { ambientes[ui.ambiente] = r.db; mutado(); aviso('Respaldo importado: ' + r.db.solicitudes.length + ' solicitudes y ' + r.db.cambios.length + ' cambios.', 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'probar') {
    const r = Negocio.probarRecuperacion(db(), u, texto, ahora);
    if (r.ok) { mutado(); aviso((r.coincide ? 'La recuperación coincide. ' : 'Los conteos no coinciden. ') + r.detalle, r.coincide ? 'ok' : 'error'); } else aviso(r.error, 'error');
  } else if (tipo === 'clientes') {
    const r = Negocio.importarClientes(db(), u, texto, ahora);
    if (r.ok) { mutado(); aviso('Clientes: ' + r.nuevos + ' nuevos, ' + r.actualizados + ' actualizados, ' + r.rechazados + ' rechazados.', 'ok'); } else aviso(r.error, 'error');
  }
  render();
}

app.addEventListener('submit', async (e) => {
  e.preventDefault();
  const form = e.target, tipo = form.dataset.form, fd = new FormData(form), ahora = new Date(), u = usuario();
  ui.aviso = null;
  if (tipo === 'ingreso') {
    ui.usuarioId = val(fd, 'uid'); ui.tab = 'bandeja'; ui.sel = null;
    Negocio.registrarIngreso(db(), usuario(), ahora); mutado();
  } else if (tipo === 'admin-inicial') {
    const r = Negocio.crearAdminInicial(db(), { nombre: val(fd, 'nombre'), id: val(fd, 'id') }, ahora);
    if (r.ok) { mutado(); ui.usuarioId = val(fd, 'id').trim().toLowerCase(); ui.tab = 'cuentas'; aviso('Cuenta creada. Ahora crea las demás cuentas e importa el directorio de clientes.', 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'registrar') {
    const datos = Object.fromEntries(['clienteId', 'pedido', 'canal', 'fechaRecepcion', 'responsableId', 'asunto', 'contactoNombre', 'contactoMedio'].map((k) => [k, val(fd, k)]));
    ui.borrador = datos;
    let r = Negocio.registrarSolicitud(db(), u, datos, ahora);
    if (!r.ok && r.duplicado) {
      const dec = await dialogo('Posible duplicado', esc(r.error), [{ texto: 'Cancelar', valor: 'no' }, { texto: 'Abrir la existente', valor: 'abrir' }, { texto: 'Continuar y guardar', valor: 'seguir', clase: 'prim' }]);
      if (dec === 'abrir') { ui.sel = r.duplicado.id; ui.tab = 'bandeja'; render(); return; }
      if (dec === 'seguir') r = Negocio.registrarSolicitud(db(), u, datos, ahora, { ignorarDuplicado: true });
      else { render(); return; }
    }
    if (r.ok) { mutado(); ui.borrador = null; ui.sel = r.solicitud.id; aviso('Solicitud registrada. Referencia para el cliente: ' + r.solicitud.ref, 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'editar') {
    const r = Negocio.editarSolicitud(db(), u, ui.sel, { estado: val(fd, 'estado'), canal: val(fd, 'canal'), pedido: val(fd, 'pedido'), clienteId: val(fd, 'clienteId'), asunto: val(fd, 'asunto') }, ahora);
    if (r.ok) { mutado(); aviso('Cambios guardados y registrados en la historia.', 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'reasignar') {
    const r = Negocio.reasignar(db(), u, ui.sel, val(fd, 'nuevo'), val(fd, 'motivo'), ahora);
    if (r.ok) { mutado(); aviso('Solicitud reasignada.', 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'anular') {
    const r = Negocio.anular(db(), u, ui.sel, val(fd, 'motivo'), ahora);
    if (r.ok) { mutado(); aviso('Solicitud anulada; conserva su historia.', 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'lote') {
    const r = Negocio.reasignarLote(db(), u, fd.getAll('ids'), val(fd, 'nuevo'), val(fd, 'motivo'), ahora);
    if (r.ok) { mutado(); aviso(r.reasignadas + ' solicitudes reasignadas, cada una con su propio registro.', 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'usuario') {
    const r = Negocio.crearUsuario(db(), u, { nombre: val(fd, 'nombre'), id: val(fd, 'id'), rol: val(fd, 'rol') }, ahora);
    if (r.ok) { mutado(); aviso('Cuenta creada.', 'ok'); } else aviso(r.error, 'error');
  } else if (tipo === 'rol') {
    const r = Negocio.cambiarRol(db(), u, val(fd, 'id'), val(fd, 'rol'), ahora);
    if (r.ok) { mutado(); aviso('Rol actualizado y auditado.', 'ok'); } else aviso(r.error, 'error');
  }
  render();
});

window.Aurora = { Negocio, ambientes, ui, render, semillaCapacitacion };
render();
