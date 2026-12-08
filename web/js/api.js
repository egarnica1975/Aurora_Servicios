'use strict';
/* =====================================================================
   CLIENTE DE LA API (D2): el resto de la interfaz no conoce HTTP.
   El token vive solo en la memoria de esta pestaña (D4): recargar o cerrar la pestaña cierra la sesión.
   Los errores salen siempre como { estado, mensaje, datos } con el mensaje del servidor en español.
   ===================================================================== */
const Api = (() => {
  let token = null;
  let persona = null;
  let alExpirar = () => {};

  async function llamar(metodo, ruta, cuerpo) {
    const cab = { 'Accept': 'application/json' };
    if (cuerpo !== undefined) cab['Content-Type'] = 'application/json';
    if (token) cab['Authorization'] = 'Bearer ' + token;
    let r;
    try {
      r = await fetch(ruta, { method: metodo, headers: cab, body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });
    } catch (e) {
      throw { estado: 0, mensaje: 'No hay conexión con el servidor. Revisa tu red e inténtalo de nuevo.', datos: null };
    }
    let datos = null;
    try { datos = await r.json(); } catch (e) { /* respuesta sin cuerpo JSON */ }
    if (!r.ok) {
      const mensaje = (datos && datos.error) || 'Ocurrió un problema. Inténtalo de nuevo; si continúa, avisa al administrador técnico.';
      if (r.status === 401 && token) { cerrar(); alExpirar(mensaje); }   // sesión vencida o token inválido
      throw { estado: r.status, mensaje, datos };
    }
    return datos;
  }

  async function ingresar(correo, clave) {
    const d = await llamar('POST', '/auth/ingreso', { correo, clave });
    token = d.token; persona = d.usuario;
    return persona;
  }
  function cerrar() { token = null; persona = null; }

  return {
    ingresar, cerrar, llamar,
    get: (ruta) => llamar('GET', ruta),
    post: (ruta, cuerpo) => llamar('POST', ruta, cuerpo === undefined ? {} : cuerpo),
    patch: (ruta, cuerpo) => llamar('PATCH', ruta, cuerpo),
    put: (ruta, cuerpo) => llamar('PUT', ruta, cuerpo),
    usuario: () => persona,
    abierta: () => token !== null,
    cuandoExpire: (fn) => { alExpirar = fn; }
  };
})();
