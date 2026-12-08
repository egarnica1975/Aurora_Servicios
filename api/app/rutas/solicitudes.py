from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.datos import repositorio as repo
from app.datos.conexion import transaccion
from app.dominio import reglas
from app.errores import ErrorNegocio
from app.seguridad import con_contenido

router = APIRouter(tags=["solicitudes"], dependencies=[Depends(con_contenido)])


class NuevaSolicitud(BaseModel):
    cliente_id: str | None = None
    asunto: str | None = None
    canal: str | None = None
    fecha_recepcion: datetime | None = None
    responsable_id: str | None = None
    contacto_nombre: str | None = None
    contacto_medio: str | None = None
    pedido_ref: str | None = None
    ignorar_duplicado: bool = False


class Edicion(BaseModel):
    version: int | None = None
    cliente_id: str | None = None
    asunto: str | None = None
    canal: str | None = None
    estado: str | None = None
    pedido_ref: str | None = None


class Reasignacion(BaseModel):
    responsable_id: str
    motivo: str | None = None
    version: int | None = None


class Lote(BaseModel):
    refs: list[str]
    responsable_id: str
    motivo: str | None = None


class Anulacion(BaseModel):
    motivo: str | None = None
    version: int | None = None


class Ausencia(BaseModel):
    ausente: bool


def _existente(cur, ref):
    s = repo.solicitud(cur, ref)
    if not s:
        raise ErrorNegocio("La solicitud no existe.", 404)
    return s


@router.post("/solicitudes", status_code=201)
def registrar(d: NuevaSolicitud, u: dict = Depends(con_contenido)):
    datos = d.model_dump()
    with transaccion(u) as cur:
        r = repo.colaborador(cur, datos["responsable_id"]) if datos["responsable_id"] else None
        ok_cli = bool(datos["cliente_id"]) and repo.cliente_existe(cur, datos["cliente_id"])
        dup = repo.buscar_duplicado(cur, datos["cliente_id"], (datos["pedido_ref"] or "").strip() or None)
        v = reglas.validar_registro(u, datos, repo.catalogo(cur, "canal"), ok_cli, r, dup, d.ignorar_duplicado)
        return {"solicitud": repo.insertar_solicitud(cur, v, u["id"])}


@router.get("/solicitudes")
def buscar(ref: str | None = None, cliente: str | None = None, pedido: str | None = None,
           responsable_id: str | None = None, estado: str | None = None,
           desde: str | None = None, hasta: str | None = None):
    with transaccion() as cur:
        lista = repo.buscar(cur, dict(ref=ref, cliente=cliente, pedido=pedido, responsable_id=responsable_id,
                                      estado=estado, desde=desde, hasta=hasta))
        return {"solicitudes": lista, **repo.contar(cur), "limite": 200}


@router.get("/solicitudes/sin-responsable-activo")
def sin_responsable(u: dict = Depends(con_contenido)):
    with transaccion(u) as cur:
        return {"solicitudes": repo.sin_responsable_activo(cur)}


@router.get("/solicitudes/{ref}")
def detalle(ref: str, u: dict = Depends(con_contenido)):
    with transaccion(u) as cur:
        return {"solicitud": _existente(cur, ref), "historia": repo.historia(cur, ref)}


@router.patch("/solicitudes/{ref}")
def editar(ref: str, d: Edicion, u: dict = Depends(con_contenido)):
    with transaccion(u) as cur:
        s = _existente(cur, ref)
        nuevo = reglas.calcular_edicion(u, s, d.model_dump(exclude={"version"}), repo.catalogo(cur, "canal"),
                                        repo.catalogo(cur, "estado"), lambda i: repo.cliente_existe(cur, i))
        repo.actualizar_solicitud(cur, ref, d.version, nuevo)
        return {"solicitud": repo.solicitud(cur, ref)}


def _reasignar(cur, u, s, nuevo_id, motivo, version=None):
    nuevo = repo.colaborador(cur, nuevo_id)
    return nuevo, version


@router.post("/solicitudes/{ref}/reasignar")
def reasignar(ref: str, d: Reasignacion, u: dict = Depends(con_contenido)):
    with transaccion(u, d.motivo) as cur:
        s = _existente(cur, ref)
        nuevo = repo.colaborador(cur, d.responsable_id)
        reglas.validar_reasignar(u, s, nuevo, d.motivo)
        repo.actualizar_solicitud(cur, ref, d.version, {"responsable_id": nuevo["id"]})
        return {"solicitud": repo.solicitud(cur, ref)}


@router.post("/solicitudes/{ref}/asumir")
def asumir(ref: str, u: dict = Depends(con_contenido)):
    with transaccion(u, reglas.MOTIVO_ASUME) as cur:
        s = _existente(cur, ref)
        reglas.validar_asumir(u, s, repo.colaborador(cur, s["responsable_id"]))
        repo.actualizar_solicitud(cur, ref, None, {"responsable_id": u["id"]})
        return {"solicitud": repo.solicitud(cur, ref)}


@router.post("/solicitudes/reasignar-lote")
def reasignar_lote(d: Lote, u: dict = Depends(con_contenido)):
    """Todo o nada: si una solicitud no puede reasignarse, no se reasigna ninguna."""
    reglas.validar_lote(u, d.refs, d.motivo)
    with transaccion(u, d.motivo) as cur:
        nuevo = repo.colaborador(cur, d.responsable_id)
        for ref in d.refs:
            s = _existente(cur, ref)
            reglas.validar_reasignar(u, s, nuevo, d.motivo)
            repo.actualizar_solicitud(cur, ref, None, {"responsable_id": nuevo["id"]})
        return {"reasignadas": len(d.refs)}


@router.post("/solicitudes/{ref}/anular")
def anular(ref: str, d: Anulacion, u: dict = Depends(con_contenido)):
    with transaccion(u, d.motivo) as cur:
        s = _existente(cur, ref)
        m = reglas.validar_anulacion(u, s, d.motivo)
        repo.actualizar_solicitud(cur, ref, d.version, {"anulada": True, "motivo_anulacion": m})
        return {"solicitud": repo.solicitud(cur, ref)}


@router.put("/colaboradores/{id_}/ausencia")
def ausencia(id_: str, d: Ausencia, u: dict = Depends(con_contenido)):
    with transaccion(u) as cur:
        c = repo.colaborador(cur, id_)
        reglas.validar_ausencia(u, c)
        repo.actualizar_colaborador(cur, id_, ausente=d.ausente)
        repo.auditar(cur, u["id"], "Marcar ausente" if d.ausente else "Marcar presente", c["nombre"])
        pend = [s for s in repo.sin_responsable_activo(cur) if s["responsable_id"] == id_] if d.ausente else []
        return {"sin_responsable": [s["ref"] for s in pend]}
