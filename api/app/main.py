import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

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


app.include_router(auth.router)
app.include_router(solicitudes.router)
app.include_router(administracion.router)


@app.get("/salud")
def salud():
    return {"estado": "ok"}


# El front (web/) lo entrega esta misma API en el mismo dominio (D-15): sin CORS y un solo servicio.
# Va al final para que las rutas de la API tengan prioridad.
_WEB = Path(__file__).resolve().parents[2] / "web"
if _WEB.is_dir():
    app.mount("/", StaticFiles(directory=_WEB, html=True), name="web")
