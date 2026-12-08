'use strict';
/* =====================================================================
   DATOS FICTICIOS DE CAPACITACIÓN (se generan con las mismas reglas)
   ===================================================================== */
function semillaCapacitacion() {
  const N = Negocio;
  const db = N.nuevaBase('capacitacion');
  db.clientes = [
    ['CLI-001', 'Colegio Los Cedros'], ['CLI-002', 'Colegio Nuevo Horizonte'], ['CLI-003', 'Papelería La Esquina'],
    ['CLI-004', 'Ferretería El Tornillo Feliz'], ['CLI-005', 'Clínica Dental Sonrisas'], ['CLI-006', 'Consultorio Jurídico Pérez y Asociados'],
    ['CLI-007', 'Contadores Asociados del Valle'], ['CLI-008', 'Restaurante El Fogón'], ['CLI-009', 'Taller Mecánico Rápido'],
    ['CLI-010', 'Colegio Rayuela'], ['CLI-011', 'Inmobiliaria Casa Segura'], ['CLI-012', 'Agencia de Viajes Brújula'],
    ['CLI-013', 'Gimnasio Fuerza Viva'], ['CLI-014', 'Droguería Salud Total'], ['CLI-015', 'Constructora Cimiento']
  ].map(([id, nombre]) => ({ id, nombre }));
  db.colaboradores = [
    ['ana.ruiz', 'Ana Ruiz', 'agente'], ['luis.mora', 'Luis Mora', 'agente'], ['camila.pardo', 'Camila Pardo', 'agente'],
    ['diego.salas', 'Diego Salas', 'agente'], ['marta.velez', 'Marta Vélez', 'coordinador'], ['julian.ortiz', 'Julián Ortiz (Ventas)', 'consulta'],
    ['soporte', 'Soporte Técnico (proveedor)', 'administrador técnico']
  ].map(([id, nombre, rol]) => ({ id, nombre, rol, ausente: false }));
  const U = (id) => N.col(db, id);
  const T = (d, h, m) => new Date(2026, 10, d, h, m);
  const filas = [
    [2, 8, 15, 'ana.ruiz', 1, 'Entrega incompleta de resmas tamaño carta', 'teléfono', 'PED1001'],
    [2, 9, 40, 'luis.mora', 3, 'Factura con valor distinto al cotizado', 'correo', 'PED1002'],
    [3, 10, 5, 'camila.pardo', 5, 'Cambio de producto por referencia errada', 'mensajería', 'PED1007'],
    [3, 11, 30, 'diego.salas', 2, 'Consulta por fecha de entrega de cuadernos', 'teléfono', 'PED1010'],
    [4, 8, 50, 'ana.ruiz', 8, 'Solicitud de cotización de tóner', 'correo', ''],
    [4, 14, 10, 'luis.mora', 4, 'Caja de bolígrafos llegó dañada', 'mensajería', 'PED1015'],
    [5, 9, 0, 'camila.pardo', 6, 'Aclarar frecuencia del pedido periódico mensual', 'correo', ''],
    [5, 15, 20, 'diego.salas', 9, 'Entrega fuera del horario acordado', 'teléfono', 'PED1021'],
    [6, 8, 30, 'ana.ruiz', 10, 'Faltan tres cajas de marcadores', 'mensajería', 'PED1025'],
    [6, 10, 45, 'luis.mora', 7, 'Corrección de dirección de entrega', 'correo', 'PED1026'],
    [9, 9, 15, 'camila.pardo', 11, 'Consulta por precio de papel carta', 'teléfono', ''],
    [9, 11, 0, 'diego.salas', 1, 'Reclamo por segunda entrega incompleta', 'mensajería', 'PED1048'],
    [10, 8, 20, 'ana.ruiz', 12, 'Cambio de contacto para facturación', 'correo', ''],
    [10, 13, 35, 'luis.mora', 13, 'Producto distinto al pedido', 'teléfono', 'PED1033'],
    [11, 9, 50, 'camila.pardo', 14, 'Solicitud de nota crédito', 'correo', 'PED1036'],
    [11, 16, 5, 'diego.salas', 15, 'Consulta por estado del pedido', 'mensajería', 'PED1040'],
    [12, 8, 40, 'ana.ruiz', 3, 'Pedido repetido por error del cliente', 'teléfono', 'PED1042'],
    [12, 10, 25, 'luis.mora', 2, 'Retraso en entrega de formatos', 'correo', 'PED1044'],
    [13, 9, 10, 'camila.pardo', 5, 'Aclaración sobre garantía de sillas', 'mensajería', ''],
    [13, 14, 45, 'diego.salas', 1, 'Faltante en la entrega del pedido PED1048', 'teléfono', 'PED1048'],
    [16, 8, 55, 'ana.ruiz', 8, 'Cambio de presentación de servilletas', 'correo', 'PED1050'],
    [16, 11, 15, 'luis.mora', 4, 'Entrega en sede equivocada', 'mensajería', 'PED1052'],
    [17, 9, 30, 'camila.pardo', 9, 'Consulta por descuento por volumen', 'teléfono', ''],
    [17, 15, 0, 'diego.salas', 6, 'Factura duplicada', 'correo', 'PED1055'],
    [18, 10, 10, 'ana.ruiz', 7, 'Solicitud de visita del asesor comercial', 'mensajería', '']
  ];
  const refs = [];
  for (const [d, h, m, ag, c, asunto, canal, pedido] of filas) {
    const f = T(d, h, m);
    const r = N.registrarSolicitud(db, U(ag), { clienteId: db.clientes[c - 1].id, asunto, canal, pedido,
      fechaRecepcion: f.toISOString(), responsableId: ag, contactoNombre: 'Contacto ' + db.clientes[c - 1].nombre.split(' ')[0],
      contactoMedio: canal === 'correo' ? 'compras@ejemplo.test' : '300 000 0000' }, T(d, h, m + 6), { ignorarDuplicado: true });
    refs.push(r.solicitud.id);
  }
  const ed = (i, u, c, d, h, m) => N.editarSolicitud(db, U(u), refs[i - 1], c, T(d, h, m));
  ed(1, 'ana.ruiz', { estado: 'En gestión' }, 2, 11, 0);
  ed(3, 'camila.pardo', { estado: 'En gestión' }, 4, 9, 30);
  ed(8, 'diego.salas', { estado: 'En gestión' }, 6, 9, 0);
  ed(12, 'diego.salas', { estado: 'En gestión' }, 9, 13, 0);
  ed(21, 'ana.ruiz', { estado: 'En gestión' }, 16, 14, 0);
  N.reasignar(db, U('marta.velez'), refs[5], 'ana.ruiz', 'Balance de carga entre agentes', T(5, 10, 0));
  N.reasignar(db, U('marta.velez'), refs[11], 'camila.pardo', 'Se asigna a quien atendió un caso previo del cliente', T(10, 9, 0));
  N.reasignar(db, U('marta.velez'), refs[11], 'ana.ruiz', 'Camila queda con la cartera de clínicas', T(12, 9, 30));
  N.anular(db, U('marta.velez'), refs[16], 'Registrada por duplicidad; el cliente repitió la solicitud', T(12, 11, 0));
  db.respaldos = []; db.auditoria = [];
  return N.congelar(db);
}
