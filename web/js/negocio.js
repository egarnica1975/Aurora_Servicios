'use strict';
/* =====================================================================
   NEGOCIO: reglas de H1 independientes de la pantalla.
   Todas las funciones reciben la base de datos (db), el usuario y la
   fecha ("ahora") y devuelven {ok:true,...} o {ok:false,error:'...'}.
   Los cambios y la auditoría solo se agregan; no hay función que los edite.
   ===================================================================== */
const CANALES = ['mensajería', 'correo', 'teléfono'];
const ESTADOS = ['Abierta', 'En gestión'];
const ROLES = ['agente', 'coordinador', 'consulta', 'administrador técnico'];

const Negocio = (() => {
  const err = (m, extra) => Object.assign({ ok: false, error: m }, extra || {});
  const ok = (x) => Object.assign({ ok: true }, x || {});
  const iso = (d) => d.toISOString();
  const pad = (n, l = 2) => String(n).padStart(l, '0');

  const nuevaBase = (ambiente) => ({
    version: 1, ambiente, clientes: [], colaboradores: [], solicitudes: [],
    cambios: [], auditoria: [], respaldos: [], contadores: {}
  });
  const col = (db, id) => db.colaboradores.find((c) => c.id === id);
  const cli = (db, id) => db.clientes.find((c) => c.id === id);
  const sol = (db, id) => db.solicitudes.find((s) => s.id === id);
  const nombreCol = (db, id) => (col(db, id) ? col(db, id).nombre : id || '');
  const nombreCli = (db, id) => (cli(db, id) ? cli(db, id).nombre : id || '');
  const puedeSerResponsable = (c) => c && (c.rol === 'agente' || c.rol === 'coordinador');

  function auditar(db, usuarioId, accion, detalle, ahora) {
    db.auditoria.push(Object.freeze({ fecha: iso(ahora), usuarioId, accion, detalle: detalle || '' }));
  }
  // Se crea en la misma operación que modifica el dato y queda congelado.
  function registrarCambio(db, s, usuario, campo, anterior, nuevo, ahora, motivo) {
    db.cambios.push(Object.freeze({
      id: 'C' + (db.cambios.length + 1), solicitudId: s.id, fecha: iso(ahora),
      usuarioId: usuario.id, campo, anterior: String(anterior == null ? '' : anterior),
      nuevo: String(nuevo == null ? '' : nuevo), motivo: motivo || ''
    }));
  }
  function congelar(db) {
    db.cambios = db.cambios.map((c) => Object.freeze(c));
    db.auditoria = db.auditoria.map((a) => Object.freeze(a));
    return db;
  }

  /* ---------- Solicitudes ---------- */
  function buscarDuplicado(db, clienteId, pedido, excluirId) {
    const p = (pedido || '').trim();
    if (!clienteId || !p) return null;
    return db.solicitudes.find((s) => !s.anulada && s.id !== excluirId &&
      s.clienteId === clienteId && s.pedido.toLowerCase() === p.toLowerCase()) || null;
  }

  function registrarSolicitud(db, u, d, ahora, opciones) {
    if (!['agente', 'coordinador'].includes(u.rol)) return err('Tu rol no permite registrar solicitudes.');
    const faltan = [];
    if (!d.clienteId) faltan.push('cliente');
    if (!(d.asunto || '').trim()) faltan.push('asunto');
    if (!d.canal) faltan.push('canal');
    if (!d.fechaRecepcion) faltan.push('fecha de recepción');
    if (!d.responsableId) faltan.push('responsable');
    if (faltan.length) return err('Falta el campo obligatorio: ' + faltan.join(', ') + '.');
    if (!CANALES.includes(d.canal)) return err('Canal no válido. Opciones: ' + CANALES.join(', ') + '.');
    if (!cli(db, d.clienteId)) return err('El cliente no existe en el directorio.');
    if (isNaN(new Date(d.fechaRecepcion))) return err('La fecha de recepción no es válida.');
    const r = col(db, d.responsableId);
    if (!puedeSerResponsable(r)) return err('El responsable debe ser un agente o el coordinador.');
    if (r.ausente) return err('El responsable está marcado como ausente.');
    if (u.rol === 'agente' && d.responsableId !== u.id) return err('Un agente solo puede registrar solicitudes de las que es responsable.');
    const cn = (d.contactoNombre || '').trim(), cm = (d.contactoMedio || '').trim();
    if ((cn && !cm) || (!cn && cm)) return err('El contacto lleva solo nombre y un medio (teléfono o correo); completa ambos o ninguno.');
    const pedido = (d.pedido || '').trim();
    if (!(opciones && opciones.ignorarDuplicado)) {
      const dup = buscarDuplicado(db, d.clienteId, pedido);
      if (dup) return err('Posible duplicado: el cliente ya tiene la solicitud ' + dup.ref + ' abierta para ese pedido.', { duplicado: dup });
    }
    const anio = ahora.getFullYear();
    const n = (db.contadores[anio] || 0) + 1;
    db.contadores[anio] = n;
    const ref = 'SOL-' + anio + '-' + pad(n, 5);
    const s = {
      id: ref, ref, clienteId: d.clienteId,
      contacto: cn ? { nombre: cn, medio: cm } : null,
      pedido, asunto: d.asunto.trim(), canal: d.canal, estado: 'Abierta',
      responsableId: d.responsableId, fechaRecepcion: iso(new Date(d.fechaRecepcion)),
      fechaRegistro: iso(ahora), registradaPor: u.id, anulada: false, motivoAnulacion: ''
    };
    db.solicitudes.push(s);
    registrarCambio(db, s, u, 'registro', '', 'Solicitud registrada con estado Abierta', ahora);
    return ok({ solicitud: s });
  }

  function puedeEditar(u, s) {
    if (!s || s.anulada) return false;
    return u.rol === 'coordinador' || (u.rol === 'agente' && s.responsableId === u.id);
  }

  function editarSolicitud(db, u, id, c, ahora) {
    const s = sol(db, id);
    if (!s) return err('La solicitud no existe.');
    if (s.anulada) return err('La solicitud está anulada y no admite cambios.');
    if (!puedeEditar(u, s)) return err('Tu rol no permite editar esta solicitud.');
    const nuevo = {};
    if (c.clienteId !== undefined && c.clienteId !== s.clienteId) {
      if (!cli(db, c.clienteId)) return err('El cliente no existe en el directorio.');
      nuevo.clienteId = c.clienteId;
    }
    if (c.asunto !== undefined && c.asunto.trim() !== s.asunto) {
      if (!c.asunto.trim()) return err('Falta el campo obligatorio: asunto.');
      nuevo.asunto = c.asunto.trim();
    }
    if (c.canal !== undefined && c.canal !== s.canal) {
      if (!CANALES.includes(c.canal)) return err('Canal no válido. Opciones: ' + CANALES.join(', ') + '.');
      nuevo.canal = c.canal;
    }
    if (c.estado !== undefined && c.estado !== s.estado) {
      if (!ESTADOS.includes(c.estado)) return err('Estado no válido. Opciones: ' + ESTADOS.join(', ') + '.');
      nuevo.estado = c.estado;
    }
    if (c.pedido !== undefined && c.pedido.trim() !== s.pedido) nuevo.pedido = c.pedido.trim();
    if (!Object.keys(nuevo).length) return err('No hay cambios para guardar.');
    if (nuevo.clienteId !== undefined) { registrarCambio(db, s, u, 'cliente', nombreCli(db, s.clienteId), nombreCli(db, nuevo.clienteId), ahora); s.clienteId = nuevo.clienteId; }
    if (nuevo.pedido !== undefined) { registrarCambio(db, s, u, 'pedido', s.pedido || '(sin pedido)', nuevo.pedido || '(sin pedido)', ahora); s.pedido = nuevo.pedido; }
    if (nuevo.asunto !== undefined) { registrarCambio(db, s, u, 'asunto', s.asunto, nuevo.asunto, ahora); s.asunto = nuevo.asunto; }
    if (nuevo.canal !== undefined) { registrarCambio(db, s, u, 'canal', s.canal, nuevo.canal, ahora); s.canal = nuevo.canal; }
    if (nuevo.estado !== undefined) { registrarCambio(db, s, u, 'estado', s.estado, nuevo.estado, ahora); s.estado = nuevo.estado; }
    return ok({ solicitud: s });
  }

  /* ---------- Asignación ---------- */
  function reasignarUna(db, u, s, nuevoId, motivo, ahora) {
    const m = (motivo || '').trim();
    if (!m) return err('La reasignación exige un motivo.');
    if (s.anulada) return err(s.ref + ': está anulada y no se puede reasignar.');
    const n = col(db, nuevoId);
    if (!puedeSerResponsable(n)) return err('El nuevo responsable debe ser un agente o el coordinador.');
    if (n.ausente) return err('El nuevo responsable está marcado como ausente.');
    if (n.id === s.responsableId) return err(s.ref + ': ya tiene a ese responsable.');
    registrarCambio(db, s, u, 'responsable', nombreCol(db, s.responsableId), n.nombre, ahora, m);
    s.responsableId = n.id;
    return ok();
  }
  function reasignar(db, u, id, nuevoId, motivo, ahora) {
    const s = sol(db, id);
    if (!s) return err('La solicitud no existe.');
    if (u.rol !== 'coordinador') return err('Solo el coordinador reasigna solicitudes de otro agente; solicítaselo.');
    return reasignarUna(db, u, s, nuevoId, motivo, ahora);
  }
  function sinResponsableActivo(db) {
    return db.solicitudes.filter((s) => !s.anulada && col(db, s.responsableId) && col(db, s.responsableId).ausente);
  }
  function asumir(db, u, id, ahora) {
    const s = sol(db, id);
    if (!s) return err('La solicitud no existe.');
    if (u.rol !== 'agente' && u.rol !== 'coordinador') return err('Tu rol no permite asumir solicitudes.');
    const actual = col(db, s.responsableId);
    if (!actual || !actual.ausente) return err('Solo se pueden asumir solicitudes sin responsable activo; si el responsable está activo, debe reasignarla el coordinador.');
    return reasignarUna(db, u, s, u.id, 'Asume por ausencia del responsable', ahora);
  }
  function reasignarLote(db, u, ids, nuevoId, motivo, ahora) {
    if (u.rol !== 'coordinador') return err('Solo el coordinador reasigna por lote.');
    if (!(motivo || '').trim()) return err('La reasignación exige un motivo.');
    if (!ids.length) return err('Selecciona al menos una solicitud.');
    let hechas = 0;
    for (const id of ids) {
      const s = sol(db, id);
      if (!s) continue;
      const r = reasignarUna(db, u, s, nuevoId, motivo, ahora);
      if (!r.ok) return err(r.error + ' (reasignadas antes del error: ' + hechas + ')');
      hechas++;
    }
    return ok({ reasignadas: hechas });
  }
  function marcarAusencia(db, u, colId, ausente, ahora) {
    if (u.rol !== 'coordinador') return err('Solo el coordinador marca ausencias.');
    const c = col(db, colId);
    if (!puedeSerResponsable(c)) return err('Solo se marca ausencia de agentes o del coordinador.');
    c.ausente = !!ausente;
    auditar(db, u.id, ausente ? 'Marcar ausente' : 'Marcar presente', c.nombre, ahora);
    return ok({ sinResponsable: ausente ? sinResponsableActivo(db).filter((s) => s.responsableId === c.id) : [] });
  }
  function anular(db, u, id, motivo, ahora) {
    const s = sol(db, id);
    if (!s) return err('La solicitud no existe.');
    if (u.rol !== 'coordinador') return err('Solo el coordinador anula solicitudes.');
    if (s.anulada) return err('La solicitud ya está anulada.');
    if (!(motivo || '').trim()) return err('La anulación exige un motivo.');
    registrarCambio(db, s, u, 'anulada', 'No', 'Sí', ahora, motivo.trim());
    s.anulada = true; s.motivoAnulacion = motivo.trim();
    return ok({ solicitud: s });
  }
  // Guardas explícitas: la historia y las solicitudes no se editan ni se borran.
  const editarCambio = () => err('La historia es inmutable: los cambios registrados no se editan.');
  const eliminarCambio = () => err('La historia es inmutable: los cambios registrados no se eliminan.');
  const eliminarSolicitud = () => err('Las solicitudes no se eliminan; solo pueden anularse con motivo.');

  /* ---------- Búsqueda y línea de tiempo ---------- */
  const ymd = (isoStr) => { const d = new Date(isoStr); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); };
  function buscar(db, f) {
    const t = (x) => (x || '').trim().toLowerCase();
    return db.solicitudes.filter((s) => {
      if (f.ref && !s.ref.toLowerCase().includes(t(f.ref))) return false;
      if (f.cliente && !(nombreCli(db, s.clienteId).toLowerCase().includes(t(f.cliente)) || s.clienteId.toLowerCase().includes(t(f.cliente)))) return false;
      if (f.pedido && !s.pedido.toLowerCase().includes(t(f.pedido))) return false;
      if (f.responsableId && s.responsableId !== f.responsableId) return false;
      if (f.estado === 'Anulada' && !s.anulada) return false;
      if (f.estado && f.estado !== 'Anulada' && (s.anulada || s.estado !== f.estado)) return false;
      if (f.desde && ymd(s.fechaRecepcion) < f.desde) return false;
      if (f.hasta && ymd(s.fechaRecepcion) > f.hasta) return false;
      return true;
    }).sort((a, b) => b.fechaRegistro.localeCompare(a.fechaRegistro) || b.ref.localeCompare(a.ref));
  }
  const lineaDeTiempo = (db, id) => db.cambios.filter((c) => c.solicitudId === id)
    .sort((a, b) => a.fecha.localeCompare(b.fecha) || a.id.localeCompare(b.id, undefined, { numeric: true }));

  /* ---------- Acceso y datos ---------- */
  function crearAdminInicial(db, d, ahora) {
    if (db.colaboradores.length) return err('Ya existen cuentas.');
    const nombre = (d.nombre || '').trim(), id = (d.id || '').trim().toLowerCase();
    if (!nombre || !id) return err('Indica el nombre de la persona y un identificador único.');
    db.colaboradores.push({ id, nombre, rol: 'administrador técnico', ausente: false });
    auditar(db, id, 'Alta de usuario', nombre + ' (administrador técnico, cuenta inicial)', ahora);
    return ok();
  }
  function crearUsuario(db, u, d, ahora) {
    if (u.rol !== 'administrador técnico') return err('Solo el administrador técnico crea cuentas.');
    const nombre = (d.nombre || '').trim(), id = (d.id || '').trim().toLowerCase();
    if (!nombre) return err('Indica el nombre de una persona.');
    if (!id) return err('Indica un identificador único de acceso.');
    if (!ROLES.includes(d.rol)) return err('Rol no válido.');
    if (col(db, id)) return err('Ese identificador ya está en uso; cada persona tiene su cuenta.');
    db.colaboradores.push({ id, nombre, rol: d.rol, ausente: false });
    auditar(db, u.id, 'Alta de usuario', nombre + ' (' + d.rol + ')', ahora);
    return ok();
  }
  function cambiarRol(db, u, id, rol, ahora) {
    if (u.rol !== 'administrador técnico') return err('Solo el administrador técnico cambia roles.');
    const c = col(db, id);
    if (!c) return err('La cuenta no existe.');
    if (!ROLES.includes(rol)) return err('Rol no válido.');
    if (c.rol === rol) return err('Esa cuenta ya tiene ese rol.');
    if (c.rol === 'administrador técnico' && db.colaboradores.filter((x) => x.rol === 'administrador técnico').length < 2)
      return err('Debe quedar al menos un administrador técnico.');
    const antes = c.rol; c.rol = rol;
    auditar(db, u.id, 'Cambio de rol', c.nombre + ': ' + antes + ' → ' + rol, ahora);
    return ok();
  }
  function registrarIngreso(db, u, ahora) {
    auditar(db, u.id, 'Inicio de sesión', 'Éxito (selector de usuario, sin contraseña)', ahora);
  }

  /* ---------- Respaldo y datos ---------- */
  function exportar(db, u, ahora) {
    if (u.rol !== 'administrador técnico') return err('Solo el administrador técnico exporta respaldos.');
    db.respaldos.push({ tipo: 'exportación', fecha: iso(ahora), usuarioId: u.id, resultado: 'Éxito',
      detalle: db.solicitudes.length + ' solicitudes, ' + db.cambios.length + ' cambios' });
    auditar(db, u.id, 'Exportar respaldo', db.solicitudes.length + ' solicitudes', ahora);
    return ok({ texto: JSON.stringify(db, null, 1) });
  }
  function leerRespaldo(texto, ambiente) {
    let d;
    try { d = JSON.parse(texto); } catch (e) { return err('El archivo no es un JSON válido.'); }
    const claves = ['clientes', 'colaboradores', 'solicitudes', 'cambios', 'auditoria', 'respaldos'];
    if (!d || d.version !== 1 || claves.some((k) => !Array.isArray(d[k])) || typeof d.contadores !== 'object')
      return err('El archivo no tiene la estructura de un respaldo de esta aplicación.');
    if (ambiente && d.ambiente !== ambiente) return err('El respaldo es del ambiente «' + d.ambiente + '»; no se mezcla con «' + ambiente + '».');
    return ok({ db: congelar(d) });
  }
  function importarRespaldo(db, u, texto, ahora) {
    if (u.rol !== 'administrador técnico') return err('Solo el administrador técnico importa respaldos.');
    const r = leerRespaldo(texto, db.ambiente);
    if (!r.ok) return r;
    r.db.respaldos.push({ tipo: 'importación', fecha: iso(ahora), usuarioId: u.id, resultado: 'Éxito',
      detalle: r.db.solicitudes.length + ' solicitudes, ' + r.db.cambios.length + ' cambios' });
    auditar(r.db, u.id, 'Importar respaldo', r.db.solicitudes.length + ' solicitudes', ahora);
    return ok({ db: r.db });
  }
  // Prueba de recuperación: carga el respaldo aparte y compara conteos con los datos actuales.
  function probarRecuperacion(db, u, texto, ahora) {
    if (u.rol !== 'administrador técnico') return err('Solo el administrador técnico prueba la recuperación.');
    const t0 = performance.now();
    const r = leerRespaldo(texto, db.ambiente);
    if (!r.ok) return r;
    const ms = Math.round(performance.now() - t0);
    const coincide = r.db.solicitudes.length === db.solicitudes.length && r.db.cambios.length === db.cambios.length;
    const detalle = 'Respaldo: ' + r.db.solicitudes.length + ' solicitudes y ' + r.db.cambios.length + ' cambios; actual: ' +
      db.solicitudes.length + ' y ' + db.cambios.length + '; tiempo de lectura ' + ms + ' ms';
    db.respaldos.push({ tipo: 'prueba de recuperación', fecha: iso(ahora), usuarioId: u.id, resultado: coincide ? 'Coincide' : 'No coincide', detalle });
    auditar(db, u.id, 'Prueba de recuperación', coincide ? 'Coincide' : 'No coincide', ahora);
    return ok({ coincide, detalle });
  }
  function parseCSV(texto) {
    const lineas = texto.replace(/^﻿/, '').split(/\r?\n/).filter((l) => l.trim());
    if (!lineas.length) return [];
    const sep = (lineas[0].match(/;/g) || []).length > (lineas[0].match(/,/g) || []).length ? ';' : ',';
    const cortar = (l) => {
      const out = []; let cur = '', q = false;
      for (let i = 0; i < l.length; i++) {
        const ch = l[i];
        if (ch === '"') { if (q && l[i + 1] === '"') { cur += '"'; i++; } else q = !q; }
        else if (ch === sep && !q) { out.push(cur); cur = ''; }
        else cur += ch;
      }
      out.push(cur); return out.map((x) => x.trim());
    };
    const enc = cortar(lineas[0]).map((x) => x.toLowerCase());
    return lineas.slice(1).map((l) => { const v = cortar(l); const o = {}; enc.forEach((h, i) => (o[h] = v[i] || '')); return o; });
  }
  function importarClientes(db, u, texto, ahora) {
    if (u.rol !== 'administrador técnico') return err('Solo el administrador técnico importa el directorio de clientes.');
    let filas;
    const t = texto.replace(/^﻿/, '').trim();
    if (t[0] === '[' || t[0] === '{') {
      try { const j = JSON.parse(t); filas = Array.isArray(j) ? j : j.clientes; } catch (e) { return err('El archivo no es un JSON válido.'); }
      if (!Array.isArray(filas)) return err('El JSON debe ser una lista de clientes o tener la clave «clientes».');
    } else filas = parseCSV(t);
    let nuevos = 0, actualizados = 0, rechazados = 0;
    for (const f of filas) {
      const id = String(f.id || '').trim(), nombre = String(f.nombre || '').trim();
      if (!id || !nombre) { rechazados++; continue; }
      const e = cli(db, id);
      if (e) { if (e.nombre !== nombre) { e.nombre = nombre; actualizados++; } }
      else { db.clientes.push({ id, nombre }); nuevos++; }
    }
    auditar(db, u.id, 'Importar clientes', nuevos + ' nuevos, ' + actualizados + ' actualizados, ' + rechazados + ' rechazados', ahora);
    return ok({ nuevos, actualizados, rechazados });
  }

  return { nuevaBase, col, cli, sol, nombreCol, nombreCli, puedeSerResponsable, puedeEditar, registrarSolicitud, editarSolicitud,
    buscarDuplicado, reasignar, reasignarLote, asumir, sinResponsableActivo, marcarAusencia, anular, editarCambio, eliminarCambio,
    eliminarSolicitud, buscar, lineaDeTiempo, crearAdminInicial, crearUsuario, cambiarRol, registrarIngreso, exportar, importarRespaldo,
    probarRecuperacion, importarClientes, congelar, auditar, ymd };
})();
