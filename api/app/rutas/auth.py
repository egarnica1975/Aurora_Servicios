from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app import identidad
from app.datos import repositorio as repo
from app.datos.conexion import transaccion
from app.errores import ErrorNegocio
from app.seguridad import usuario_actual

router = APIRouter(tags=["acceso"])


class Ingreso(BaseModel):
    correo: str
    clave: str


@router.post("/auth/ingreso")
def ingreso(d: Ingreso):
    """El ingreso pasa por la API para dejar registrado cada intento, exitoso o fallido (L07)."""
    correo = d.correo.strip().lower()
    try:
        auth_id, token = identidad.proveedor().iniciar_sesion(correo, d.clave)
    except ErrorNegocio as e:
        with transaccion() as cur:
            repo.auditar(cur, None, "Inicio de sesión fallido", f"Correo: {correo}")
        raise e
    with transaccion() as cur:
        u = repo.colaborador_por_auth(cur, auth_id)
        if not u or not u["activo"]:
            repo.auditar(cur, u["id"] if u else None, "Inicio de sesión fallido",
                         f"Correo: {correo}; la cuenta no tiene acceso")
            sin_acceso = True
        else:
            repo.auditar(cur, u["id"], "Inicio de sesión", "Éxito")
            sin_acceso = False
    if sin_acceso:
        raise ErrorNegocio("Tu cuenta no tiene acceso. Consulta al administrador técnico.", 403)
    return {"token": token, "usuario": {"id": u["id"], "nombre": u["nombre"], "rol": u["rol"]}}


@router.get("/yo")
def yo(u: dict = Depends(usuario_actual)):
    return {"id": u["id"], "nombre": u["nombre"], "rol": u["rol"], "ausente": u["ausente"]}
