'use strict';
/* =====================================================================
   BANDEJA, DETALLE E HISTORIA (etapa 3, solo lectura)
   Todo viene de la API: la pantalla solo presenta. Las acciones se conectan en las etapas 4 y 5.
   ===================================================================== */
const fmt = (iso) => (iso ? new Date(iso).toLocaleString('es-CO', { dateStyle: 'short', timeStyle: 'short' }) : '');
const opciones = (lista, sel, vacio) => (vacio ? '<option value="">' + esc(vacio) + '</option>' : '') +
  lista.map(([v, t]) => '<option value="' + esc(v) + '"' + (v === sel ? ' selected' : '') + '>' + esc(t) + '</option>').join('');

let _pedidoLista = 0, _pedidoDetalle = 0, _temporizador = null;

async function cargarMeta() {
  const [cat, col, cli] = await Promise.all([Api.get('/catalogos'), Api.get('/colaboradores'), Api.get('/clientes')]);
  ui.meta = { estados: cat.estados, canales: cat.canales, colaboradores: col.colaboradores, clientes: cli.clientes };
}

function vistaBandeja() {
  const f = ui.filtros;
  const resp = ui.meta.colaboradores.filter((c) => c.rol === 'agente' || c.rol === 'coordinador');
  return '<div class="dos"><div><div class="card"><h2>Solicitudes</h2><div class="grid" data-filtros>' +
    '<div><label>Referencia</label><input data-f="ref" value="' + esc(f.ref) + '" placeholder="SOL-2026-…"></div>' +
    '<div><label>Cliente</label><input data-f="cliente" value="' + esc(f.cliente) + '"></div>' +
    '<div><label>Pedido</label><input data-f="pedido" value="' + esc(f.pedido) + '"></div>' +
    '<div><label>Responsable</label><select data-f="responsable_id">' + opciones(resp.map((c) => [c.id, c.nombre]), f.responsable_id, 'Todos') + '</select></div>' +
    '<div><label>Estado</label><select data-f="estado">' + opciones(ui.meta.estados.concat(['Anulada']).map((e) => [e, e]), f.estado, 'Todos') + '</select></div>' +
    '<div><label>Recibida desde</label><input type="date" data-f="desde" value="' + esc(f.desde) + '"></div>' +
    '<div><label>Recibida hasta</label><input type="date" data-f="hasta" value="' + esc(f.hasta) + '"></div></div>' +
    '<p class="suave" id="conteo" role="status">Cargando…</p><div class="scroll" id="tabla"></div></div></div><div id="detalle">' +
    '<div class="card"><h2>Detalle</h2><p class="suave">Elige una solicitud de la bandeja para ver su historia.</p></div></div></div>';
}

async function cargarLista() {
  const mio = ++_pedidoLista;
  const q = new URLSearchParams();
  Object.entries(ui.filtros).forEach(([k, v]) => { if (v) q.set(k, v); });
  const c = document.getElementById('conteo'), t = document.getElementById('tabla');
  if (!c || !t) return;
  try {
    const d = await Api.get('/solicitudes' + (q.toString() ? '?' + q.toString() : ''));
    if (mio !== _pedidoLista) return;                       // llegó una respuesta más nueva
    const c2 = document.getElementById('conteo'), t2 = document.getElementById('tabla');
    if (!c2 || !t2) return;
    c2.textContent = d.solicitudes.length + ' de ' + d.total + ' solicitudes registradas (incluye ' + d.anuladas + ' anuladas; las anuladas cuentan en la cobertura de registro).' +
      (d.solicitudes.length >= d.limite ? ' Se muestran las primeras ' + d.limite + '; usa los filtros para acotar.' : '');
    t2.innerHTML = '<table class="tabla"><thead><tr><th>Referencia</th><th>Cliente</th><th>Pedido</th><th>Asunto</th><th>Canal</th><th>Estado</th><th>Responsable</th><th>Recibida</th></tr></thead><tbody>' +
      (d.solicitudes.length ? d.solicitudes.map((s) =>
        '<tr data-ref="' + esc(s.ref) + '" tabindex="0" class="' + (ui.sel === s.ref ? 'sel' : '') + '"><td>' + esc(s.ref) + '</td><td>' + esc(s.cliente) + '</td><td>' + esc(s.pedido_ref || '—') +
        '</td><td>' + esc(s.asunto) + '</td><td>' + esc(s.canal) + '</td><td>' + (s.anulada ? '<span class="chip mal">Anulada</span>' : '<span class="chip">' + esc(s.estado) + '</span>') +
        '</td><td>' + esc(s.responsable) + (s.responsable_ausente && !s.anulada ? ' <span class="chip aviso">sin responsable activo</span>' : '') + '</td><td>' + esc(fmt(s.fecha_recepcion)) + '</td></tr>').join('')
        : '<tr><td colspan="8" class="suave">No hay solicitudes con esos filtros.</td></tr>') + '</tbody></table>';
  } catch (e) {
    if (mio === _pedidoLista && document.getElementById('conteo')) { document.getElementById('conteo').textContent = e.mensaje; document.getElementById('tabla').innerHTML = ''; }
  }
}

async function cargarDetalle(ref) {
  const mio = ++_pedidoDetalle;
  const cont = document.getElementById('detalle');
  if (!cont) return;
  cont.innerHTML = '<div class="card"><h2>' + esc(ref) + '</h2><p class="suave">Cargando…</p></div>';
  try {
    const d = await Api.get('/solicitudes/' + encodeURIComponent(ref));
    if (mio !== _pedidoDetalle || !document.getElementById('detalle')) return;
    document.getElementById('detalle').innerHTML = vistaDetalle(d.solicitud, d.historia);
  } catch (e) {
    if (mio === _pedidoDetalle && document.getElementById('detalle')) document.getElementById('detalle').innerHTML = '<div class="card"><h2>' + esc(ref) + '</h2><div class="aviso-msg error">' + esc(e.mensaje) + '</div></div>';
  }
}

function vistaDetalle(s, historia) {
  const sinActivo = s.responsable_ausente && !s.anulada;
  const u = Api.usuario();
  const msg = ui.msgDetalle; ui.msgDetalle = null;
  return '<div class="card"><h2>' + esc(s.ref) + (s.anulada ? ' <span class="chip mal">Anulada</span>' : ' <span class="chip">' + esc(s.estado) + '</span>') + '</h2><dl class="kv">' +
    '<dt>Cliente</dt><dd>' + esc(s.cliente) + '</dd>' +
    '<dt>Contacto</dt><dd>' + (s.contacto_nombre ? esc(s.contacto_nombre + ' · ' + s.contacto_medio) : '—') + '</dd>' +
    '<dt>Pedido</dt><dd>' + esc(s.pedido_ref || '— (sin pedido)') + '</dd><dt>Asunto</dt><dd>' + esc(s.asunto) + '</dd><dt>Canal</dt><dd>' + esc(s.canal) + '</dd>' +
    '<dt>Responsable</dt><dd>' + esc(s.responsable) + (sinActivo ? ' <span class="chip aviso">sin responsable activo</span>' : '') + '</dd>' +
    '<dt>Recibida</dt><dd>' + esc(fmt(s.fecha_recepcion)) + '</dd><dt>Registrada</dt><dd>' + esc(fmt(s.fecha_registro)) + '</dd>' +
    (s.anulada ? '<dt>Motivo de anulación</dt><dd>' + esc(s.motivo_anulacion) + '</dd>' : '') + '</dl>' +
    '<div id="msg-detalle" role="status">' + (msg ? '<div class="aviso-msg ' + msg.tipo + '">' + esc(msg.t) + '</div>' : '') + '</div>' +
    (u && u.rol === 'consulta' ? '<p class="suave">Tu rol es de consulta: puedes ver, no modificar.</p>' : '') + accionesDetalle(s) +
    '<h3>Línea de tiempo</h3><ul class="linea">' + historia.map((c) =>
      '<li><span class="cuando">' + esc(fmt(c.fecha)) + ' · ' + esc(c.usuario) + '</span><br>' +
      (c.campo === 'registro' ? esc(c.nuevo) : '<b>' + esc(c.campo) + '</b>: ' + esc(c.anterior) + ' → ' + esc(c.nuevo)) +
      (c.motivo ? '<br><i>Motivo: ' + esc(c.motivo) + '</i>' : '') + '</li>').join('') + '</ul></div>';
}

/* Tras dibujar la pantalla: carga lo que falta (catálogos, personas, clientes) y, en la bandeja, llena la tabla */
async function prepararVista() {
  if (!ui.meta) {
    try { await cargarMeta(); } catch (e) { if (Api.abierta()) { ui.metaError = true; aviso(e.mensaje, 'error'); render(); } return; }
    if (!Api.abierta()) return;
    render(); return;
  }
  if (ui.tab === 'bandeja') { cargarLista(); if (ui.sel) cargarDetalle(ui.sel); }
  else if (ui.tab === 'panel' && ui.sin === null) { await cargarSin(); if (Api.abierta()) render(); }
  else if (ui.tab === 'auditoria' && ui.aud === null) { await cargarAud(); if (Api.abierta()) render(); }
  else if (ui.tab === 'respaldo' && ui.resp === null) { await cargarResp(); if (Api.abierta()) render(); }
}

document.addEventListener('input', (e) => {
  const f = e.target.closest('[data-f]');
  if (!f) return;
  ui.filtros[f.dataset.f] = f.value;
  clearTimeout(_temporizador);
  _temporizador = setTimeout(cargarLista, 250);
});
function elegirFila(tr) {
  if (!tr || !tr.dataset.ref) return;
  ui.sel = tr.dataset.ref;
  document.querySelectorAll('#tabla tr.sel').forEach((x) => x.classList.remove('sel'));
  tr.classList.add('sel');
  cargarDetalle(ui.sel);
}
document.addEventListener('click', (e) => elegirFila(e.target.closest('#tabla tr[data-ref]')));
document.addEventListener('keydown', (e) => { if (e.key === 'Enter') elegirFila(e.target.closest && e.target.closest('#tabla tr[data-ref]')); });
