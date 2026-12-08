'use strict';
/* =====================================================================
   REGISTRAR SOLICITUD (etapa 4)
   La pantalla recoge y envía; el servidor valida y decide (campos obligatorios, rol, duplicados, ausencias).
   Si algo falla, el formulario conserva lo digitado (borrador en memoria).
   ===================================================================== */
function aInputLocal(d) {
  const p = (n) => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + 'T' + p(d.getHours()) + ':' + p(d.getMinutes());
}

function vistaRegistrar() {
  const u = Api.usuario();
  if (ui.registrada) {
    return '<div class="card"><h2>Solicitud registrada</h2><p class="aviso-msg ok" role="status">Se registró la solicitud <b id="ref-nueva">' + esc(ui.registrada) + '</b>.</p>' +
      '<p><button class="prim" data-act="ver-registrada">Verla en la bandeja</button> <button class="sec" data-act="otra">Registrar otra</button></p></div>';
  }
  const b = ui.borrador;
  const v = (k) => esc(b[k] || '');
  const m = ui.meta;
  const resp = u.rol === 'agente' ? [u] : m.colaboradores.filter((c) => (c.rol === 'agente' || c.rol === 'coordinador') && c.activo && !c.ausente);
  return '<div class="card"><h2>Registrar solicitud</h2><p class="suave">Se registra en una sola acción. Obligatorios: cliente, asunto, canal, fecha de recepción y responsable.</p>' +
    (m.clientes.length ? '' : '<p class="aviso-msg error">El directorio de clientes está vacío; el administrador técnico debe importarlo.</p>') +
    (ui.duplicado ? '<div class="aviso-msg error" role="alert" id="dup">' + esc(ui.duplicado) + '<p><button class="prim" type="button" data-act="confirmar-dup">Registrar de todos modos</button> ' +
      '<button class="sec" type="button" data-act="corregir-dup">Corregir</button></p></div>' : '') +
    '<form data-form="registrar" novalidate><div class="grid"><div><label for="r-cliente">Cliente *</label><select id="r-cliente" name="cliente_id">' + opciones(m.clientes.map((c) => [c.id, c.nombre]), b.cliente_id, 'Elige un cliente') + '</select></div>' +
    '<div><label for="r-pedido">Pedido (opcional)</label><input id="r-pedido" name="pedido_ref" value="' + v('pedido_ref') + '"></div>' +
    '<div><label for="r-canal">Canal *</label><select id="r-canal" name="canal">' + opciones(m.canales.map((c) => [c, c]), b.canal, 'Elige un canal') + '</select></div>' +
    '<div><label for="r-fecha">Fecha y hora de recepción *</label><input id="r-fecha" type="datetime-local" name="fecha_recepcion" value="' + esc(b.fecha_recepcion || aInputLocal(new Date())) + '"></div>' +
    '<div><label for="r-resp">Responsable *</label><select id="r-resp" name="responsable_id">' + opciones(resp.map((c) => [c.id, c.nombre]), u.rol === 'agente' ? u.id : b.responsable_id, u.rol === 'agente' ? '' : 'Elige un responsable') + '</select></div></div>' +
    '<label for="r-asunto">Asunto *</label><input id="r-asunto" name="asunto" value="' + v('asunto') + '"><h3>Contacto (solo nombre y un medio)</h3><div class="grid">' +
    '<div><label for="r-cn">Nombre</label><input id="r-cn" name="contacto_nombre" value="' + v('contacto_nombre') + '"></div>' +
    '<div><label for="r-cm">Teléfono o correo</label><input id="r-cm" name="contacto_medio" value="' + v('contacto_medio') + '"></div></div>' +
    '<p><button class="prim"' + (ui.guardando ? ' disabled' : '') + '>' + (ui.guardando ? 'Guardando…' : 'Guardar solicitud') + '</button></p></form></div>';
}

async function enviarRegistro(ignorarDuplicado) {
  if (ui.guardando) return;
  const b = ui.borrador;
  const cuerpo = {
    cliente_id: b.cliente_id || null, asunto: b.asunto || null, canal: b.canal || null,
    fecha_recepcion: b.fecha_recepcion ? new Date(b.fecha_recepcion).toISOString() : null,
    responsable_id: b.responsable_id || null, contacto_nombre: b.contacto_nombre || null,
    contacto_medio: b.contacto_medio || null, pedido_ref: b.pedido_ref || null, ignorar_duplicado: !!ignorarDuplicado
  };
  ui.guardando = true; ui.aviso = null; ui.duplicado = null; render();
  try {
    const d = await Api.post('/solicitudes', cuerpo);
    ui.registrada = d.solicitud.ref; ui.borrador = {};
  } catch (e) {
    if (!Api.abierta()) { ui.guardando = false; return; }                  // la sesión venció: ya se mostró el ingreso
    if (e.datos && e.datos.requiere_confirmacion) ui.duplicado = e.mensaje;
    else aviso(e.estado === 0 ? 'No se pudo guardar la solicitud. ' + e.mensaje + ' Tus datos siguen en el formulario.' : e.mensaje, 'error');
  }
  ui.guardando = false; render();
}

// Guarda el borrador mientras se escribe, para no perderlo si falla el envío o se cambia de pestaña
document.addEventListener('input', (e) => {
  const c = e.target.closest('form[data-form=registrar] [name]');
  if (c) ui.borrador[c.name] = c.value;
});
document.addEventListener('submit', (e) => {
  const f = e.target.closest('form[data-form=registrar]');
  if (!f) return;
  e.preventDefault();
  new FormData(f).forEach((val, k) => { ui.borrador[k] = String(val); });
  enviarRegistro(false);
});
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]');
  if (!b) return;
  if (b.dataset.act === 'confirmar-dup') enviarRegistro(true);
  else if (b.dataset.act === 'corregir-dup') ui.duplicado = null;
  else if (b.dataset.act === 'otra') ui.registrada = null;
  else if (b.dataset.act === 'ver-registrada') { ui.tab = 'bandeja'; ui.sel = ui.registrada; ui.filtros = {}; ui.registrada = null; }
});
