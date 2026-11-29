"""Validación del token (JWT de Supabase Auth) y obtención de la persona autenticada."""
import jwt
from fastapi import Depends, Header

from app import config
from app.datos import repositorio as repo
from app.datos.conexion import transaccion
from app.errores import ErrorNegocio

_jwks = None


def decodificar(token: str) -> dict:
    try:
        secreto = config.jwt_secret()
        if secreto:
            return jwt.decode(token, secreto, algorithms=["HS256"], audience="authenticated")
        global _jwks
        if _jwks is None:
            _jwks = jwt.PyJWKClient(config.supabase_url().rstrip("/") + "/auth/v1/.well-known/jwks.json")
        clave = _jwks.get_signing_key_from_jwt(token).key
        return jwt.decode(token, clave, algorithms=["ES256", "RS256"], audience="authenticated")
    except jwt.ExpiredSignatureError:
        raise ErrorNegocio("Tu sesión expiró; ingresa de nuevo.", 401)
    except Exception:
        raise ErrorNegocio("Necesitas ingresar con tu cuenta.", 401)


def usuario_actual(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ErrorNegocio("Necesitas ingresar con tu cuenta.", 401)
    datos = decodificar(authorization[7:].strip())
    with transaccion() as cur:
        u = repo.colaborador_por_auth(cur, datos.get("sub"))
    if not u or not u["activo"]:
        raise ErrorNegocio("Tu cuenta no tiene acceso. Consulta al administrador técnico.", 403)
    return u


def con_contenido(u: dict = Depends(usuario_actual)) -> dict:
    """Operaciones sobre el contenido de las solicitudes: el administrador técnico no las ve."""
    if u["rol"] == "administrador técnico":
        raise ErrorNegocio("El administrador técnico gestiona cuentas y respaldos, pero no ve el contenido de las solicitudes.", 403)
    return u
