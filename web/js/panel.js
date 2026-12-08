'use strict';
/* =====================================================================
   PANEL DEL COORDINADOR (etapa 5): ausencias y reasignación por lote.
   ===================================================================== */
async function cargarSin() {
  try { ui.sin = (await Api.get('/solicitudes/sin-responsable-activo')).solicitudes; }
  catch (e) { ui.sin = []; if (Api.abierta()) ui.msgPanel = { t: e.mensaje, tipo: 'error' }; }
}

function vistaPanel() {
  const m = ui.meta;
  const personas = m.colaboradores.filter((c) => (c.rol === 'agente' || c.rol === 'coordinador') && c.activo);
  const destinos = personas.filter((c) => !c.ausente);
  const msg = ui.msgPanel; ui.msgPanel = null;
  return '<div id="msg-panel" role="status">' + (msg ? '<div class="aviso-msg ' + msg.tipo + '">' + esc(msg.t) + '</div>' : '') + '</div>' +
    '<div class="card"><h2>Colaboradores</h2><table class="tabla"><thead><tr><th>Persona</th><th>Rol</th><th>Situación</th><th></th></tr></thead><tbody>' +
    personas.map((c) => '<tr><td>' + esc(c.nombre) + '</td><td>' + esc(c.rol) + '</td><td>' + (c.ausente ? '<span class="chip aviso">Ausente</span>' : '<span class="chip ok">Presente</span>') +
      '</td><td><button class="sec" data-act="ausencia" data-v="' + esc(c.id) + '" data-aus="' + (c.ausente ? '0' : '1') + '">' + (c.ausente ? 'Marcar presente' : 'Marcar ausente') + '</button></td></tr>').join('') + '</tbody></table></div>' +
    '<div class="card"><h2>Solicitudes sin responsable activo (' + ui.sin.length + ')</h2>' + (ui.sin.length ?
      '<form data-form="lote" novalidate><div class="scroll"><table class="tabla"><thead><tr><th></th><th>Referencia</th><th>Cliente</th><th>Asunto</th><th>Responsable ausente</th></tr></thead><tbody>' +
      ui.sin.map((s) => '<tr><td><input type="checkbox" name="refs" value="' + esc(s.ref) + '" checked style="width:auto" aria-label="Incluir ' + esc(s.ref) + '"></td><td>' + esc(s.ref) + '</td><td>' + esc(s.cliente) + '</td><td>' + esc(s.asunto) + '</td><td>' + esc(s.responsable) + '</td></tr>').join('') +
      '</tbody></table></div><div class="grid"><div><label for="l-nuevo">Nuevo responsable</label><select id="l-nuevo" name="responsable_id">' + opciones(destinos.map((c) => [c.id, c.nombre])) + '</select></div>' +
      '<div><label for="l-motivo">Motivo único (obligatorio)</label><input id="l-motivo" name="motivo"></div></div><p><button class="prim">Reasignar las seleccionadas</button></p></form>'
      : '<p class="suave">No hay solicitudes sin responsable activo.</p>') + '</div>';
}

function mensajePanel(texto, tipo) {
  const c = document.getElementById('msg-panel');
  if (c) c.innerHTML = '<div class="aviso-msg ' + tipo + '">' + esc(texto) + '</div>';
}

async function refrescarPanel(msg) {
  ui.msgPanel = msg; ui.meta = null; ui.sin = null; render();
}

document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-act=ausencia]');
  if (!b) return;
  try {
    const d = await Api.put('/colaboradores/' + encodeURIComponent(b.dataset.v) + '/ausencia', { ausente: b.dataset.aus === '1' });
    const n = d.sin_responsable.length;
    refrescarPanel({ t: b.dataset.aus === '1' ? (n ? n + ' solicitud(es) quedaron sin responsable activo; reasígnalas abajo.' : 'Ausencia registrada; no quedaron solicitudes sin responsable activo.') : 'Persona marcada como presente.', tipo: 'ok' });
  } catch (err) { if (Api.abierta()) mensajePanel(err.mensaje, 'error'); }
});

document.addEventListener('submit', async (e) => {
  const f = e.target.closest('form[data-form=lote]');
  if (!f) return;
  e.preventDefault();
  const fd = new FormData(f);
  try {
    const d = await Api.post('/solicitudes/reasignar-lote', { refs: fd.getAll('refs'), responsable_id: fd.get('responsable_id') || '', motivo: fd.get('motivo') || '' });
    refrescarPanel({ t: d.reasignadas + ' solicitud(es) reasignadas.', tipo: 'ok' });
  } catch (err) { if (Api.abierta()) mensajePanel(err.mensaje, 'error'); }
});
