import logging
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.datos.conexion import transaccion
from app.errores import ErrorNegocio
from app.rutas import administracion, auth, solicitudes

log = logging.getLogger("aurora")
app = FastAPI(title="Aurora · Gestión de solicitudes", version="2.0")


@app.exception_handler(ErrorNegocio)
async def _negocio(_: Request, e: ErrorNegocio):
    return JSONResponse(status_code=e.estado, content={"error": e.mensaje, **e.extra})


@app.exception_handler(RequestValidationError)
async def _validacion(_: Request, e: RequestValidationError):
    campos = ", ".join(str(x["loc"][-1]) for x in e.errors())
    return JSONResponse(status_code=422, content={"error": f"Datos no válidos en: {campos}. Revisa el formato."})


@app.exception_handler(Exception)
async def _inesperado(_: Request, e: Exception):
    log.exception("Error inesperado")  # el detalle queda solo en el registro del servidor
    return JSONResponse(status_code=500, content={"error": "Ocurrió un problema en el servidor. Inténtalo de nuevo; si continúa, avisa al administrador técnico."})


@app.middleware("http")
async def _https_y_registro(request: Request, call_next):
    """HTTPS obligatorio en el despliegue y un registro mínimo por petición.
    El registro lleva solo método, ruta (plantilla, sin valores), estado y duración: nunca cuerpo, consulta ni identidad."""
    if config.forzar_https() and request.headers.get("x-forwarded-proto", "https") == "http":
        return RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)
    t0 = time.perf_counter()
    estado = 500
    try:
        respuesta = await call_next(request)
        estado = respuesta.status_code
        if config.forzar_https():
            respuesta.headers["Strict-Transport-Security"] = "max-age=31536000"
        return respuesta
    finally:
        ruta = getattr(request.scope.get("route"), "path", None) or "(sin ruta)"
        nivel = logging.WARNING if estado >= 500 else logging.INFO
        log.log(nivel, "peticion metodo=%s ruta=%s estado=%s ms=%d", request.method, ruta, estado, (time.perf_counter() - t0) * 1000)


app.include_router(auth.router)
app.include_router(solicitudes.router)
app.include_router(administracion.router)


@app.get("/salud")
def salud():
    return {"estado": "ok"}


@app.get("/salud/bd")
def salud_bd():
    """Comprueba la conexión a la base sin leer datos; sirve para medir arranque en frío y conexión en el despliegue."""
    t0 = time.perf_counter()
    try:
        with transaccion() as cur:
            cur.execute("select 1 as ok")
            cur.fetchone()
    except Exception:
        log.exception("Falla la conexión a la base de datos")
        return JSONResponse(status_code=503, content={"estado": "sin conexión a la base de datos"})
    return {"estado": "ok", "bd": "ok", "ms": round((time.perf_counter() - t0) * 1000)}


# El front (web/) lo entrega esta misma API en el mismo dominio (D-15): sin CORS y un solo servicio.
# Va al final para que las rutas de la API tengan prioridad.
_WEB = Path(__file__).resolve().parents[2] / "web"
if _WEB.is_dir():
    app.mount("/", StaticFiles(directory=_WEB, html=True), name="web")
