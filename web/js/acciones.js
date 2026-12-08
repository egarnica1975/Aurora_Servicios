'use strict';
/* =====================================================================
   ACCIONES SOBRE UNA SOLICITUD (etapa 5): actualizar, reasignar, asumir y anular.
   Se muestran según el rol por comodidad; quien decide es siempre el servidor y su mensaje se muestra tal cual.
   ===================================================================== */
function accionesDetalle(s) {
  const u = Api.usuario(), m = ui.meta;
  if (!u || s.anulada) return '';
  let h = '';
  const resp = m.colaboradores.filter((c) => (c.rol === 'agente' || c.rol === 'coordinador') && c.activo && !c.ausente && c.id !== s.responsable_id);
  const campo = (id, rotulo, control) => '<div><label for="' + id + '">' + rotulo + '</label>' + control + '</div>';
  if (u.rol === 'coordinador' || (u.rol === 'agente' && s.responsable_id === u.id)) {
    h += '<h3>Actualizar</h3><form data-form="editar" data-ref="' + esc(s.ref) + '" novalidate><input type="hidden" name="version" value="' + esc(s.version) + '"><div class="grid">' +
      campo('e-estado', 'Estado', '<select id="e-estado" name="estado">' + opciones(m.estados.map((e) => [e, e]), s.estado) + '</select>') +
      campo('e-canal', 'Canal', '<select id="e-canal" name="canal">' + opciones(m.canales.map((e) => [e, e]), s.canal) + '</select>') +
      campo('e-pedido', 'Pedido', '<input id="e-pedido" name="pedido_ref" value="' + esc(s.pedido_ref || '') + '">') +
      campo('e-cliente', 'Cliente', '<select id="e-cliente" name="cliente_id">' + opciones(m.clientes.map((c) => [c.id, c.nombre]), s.cliente_id) + '</select>') + '</div>' +
      '<label for="e-asunto">Asunto</label><input id="e-asunto" name="asunto" value="' + esc(s.asunto) + '"><p><button class="prim">Guardar cambios</button></p></form>';
  }
  if (u.rol === 'coordinador') {
    h += '<h3>Reasignar</h3><form data-form="reasignar" data-ref="' + esc(s.ref) + '" novalidate><input type="hidden" name="version" value="' + esc(s.version) + '">' +
      '<label for="a-nuevo">Nuevo responsable</label><select id="a-nuevo" name="responsable_id">' + opciones(resp.map((c) => [c.id, c.nombre])) + '</select>' +
      '<label for="a-motivo">Motivo (obligatorio)</label><input id="a-motivo" name="motivo"><p><button class="sec">Reasignar</button></p></form>' +
      '<h3>Anular</h3><form data-form="anular" data-ref="' + esc(s.ref) + '" novalidate><input type="hidden" name="version" value="' + esc(s.version) + '">' +
      '<label for="n-motivo">Motivo (obligatorio; la anulación no se deshace)</label><input id="n-motivo" name="motivo"><p><button class="pel">Anular solicitud</button></p></form>';
  }
  if (u.rol === 'agente' && s.responsable_id !== u.id) {
    h += s.responsable_ausente
      ? '<h3>Asumir</h3><p class="suave">Esta solicitud no tiene responsable activo.</p><p><button class="prim" data-act="asumir" data-ref="' + esc(s.ref) + '">Asumir la solicitud</button></p>'
      : '<h3>Reasignar</h3><p class="suave">El responsable actual está activo: la reasignación la hace el coordinador.</p><p><button class="sec" data-act="intentar-reasignar" data-ref="' + esc(s.ref) + '">Intentar reasignar</button></p>';
  }
  return h;
}

function mensajeDetalle(texto, tipo) {
  const c = document.getElementById('msg-detalle');
  if (c) c.innerHTML = '<div class="aviso-msg ' + tipo + '">' + esc(texto) + '</div>';
}

// Ejecuta una llamada sobre una solicitud. Si el servidor la rechaza, muestra su mensaje y no cambia lo mostrado;
// si hubo conflicto de versión, recarga la solicitud actual para reintentar.
let _ocupadaAccion = false;
async function accionSobre(ref, llamada, textoOk) {
  if (_ocupadaAccion) return;
  _ocupadaAccion = true;
  try {
    await llamada();
    ui.msgDetalle = { t: textoOk, tipo: 'ok' };
    cargarLista();
    await cargarDetalle(ref);
  } catch (e) {
    if (!Api.abierta()) return;                      // la sesión venció: ya se mostró el ingreso
    if (e.datos && e.datos.conflicto_de_version) {
      ui.msgDetalle = { t: e.mensaje + ' Se cargó la versión actual: revisa y repite el cambio.', tipo: 'error' };
      cargarLista();
      await cargarDetalle(ref);
    } else mensajeDetalle(e.mensaje, 'error');
  } finally { _ocupadaAccion = false; }
}

document.addEventListener('submit', (e) => {
  const f = e.target.closest('form[data-form]');
  if (!f || !['editar', 'reasignar', 'anular'].includes(f.dataset.form)) return;
  e.preventDefault();
  const ref = f.dataset.ref, fd = Object.fromEntries(new FormData(f).entries());
  const version = Number(fd.version);
  const ruta = '/solicitudes/' + encodeURIComponent(ref);
  if (f.dataset.form === 'editar') {
    accionSobre(ref, () => Api.patch(ruta, { version, cliente_id: fd.cliente_id, asunto: fd.asunto, canal: fd.canal, estado: fd.estado, pedido_ref: fd.pedido_ref }), 'Cambios guardados.');
  } else if (f.dataset.form === 'reasignar') {
    accionSobre(ref, () => Api.post(ruta + '/reasignar', { version, responsable_id: fd.responsable_id || '', motivo: fd.motivo || '' }), 'Solicitud reasignada.');
  } else {
    accionSobre(ref, () => Api.post(ruta + '/anular', { version, motivo: fd.motivo || '' }), 'Solicitud anulada.');
  }
});

document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]');
  if (!b || !['asumir', 'intentar-reasignar'].includes(b.dataset.act)) return;
  const ref = b.dataset.ref, ruta = '/solicitudes/' + encodeURIComponent(ref);
  if (b.dataset.act === 'asumir') accionSobre(ref, () => Api.post(ruta + '/asumir'), 'Ahora eres el responsable de la solicitud.');
  else accionSobre(ref, () => Api.post(ruta + '/reasignar', { responsable_id: Api.usuario().id, motivo: 'Solicitud de reasignación' }), 'Solicitud reasignada.');
});
