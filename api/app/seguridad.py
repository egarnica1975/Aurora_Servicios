"""Validación del token (JWT de Supabase Auth) y obtención de la persona autenticada."""
import logging

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import config
from app.datos import repositorio as repo
from app.datos.conexion import transaccion
from app.errores import ErrorNegocio

log = logging.getLogger("aurora")
_jwks = None
# Declara el esquema «Bearer» para que la documentación interactiva (/docs) muestre el botón Authorize
_esquema = HTTPBearer(auto_error=False, description="Token que devuelve POST /auth/ingreso (solo el valor, sin la palabra Bearer)")


def decodificar(token: str) -> dict:
    """El algoritmo de firma lo dice el propio token: HS256 usa el secreto compartido; los proyectos nuevos de
    Supabase firman con clave asimétrica (ES256/RS256) y se verifican con la clave pública (JWKS)."""
    try:
        alg = jwt.get_unverified_header(token).get("alg")
        if alg == "HS256":
            secreto = config.jwt_secret()
            if not secreto:
                raise ValueError("el token es HS256 pero falta SUPABASE_JWT_SECRET")
            return jwt.decode(token, secreto, algorithms=["HS256"], audience="authenticated")
        global _jwks
        if _jwks is None:
            url = config.supabase_url()
            if not url:
                raise ValueError("falta SUPABASE_URL para obtener la clave pública")
            _jwks = jwt.PyJWKClient(url.rstrip("/") + "/auth/v1/.well-known/jwks.json")
        clave = _jwks.get_signing_key_from_jwt(token).key
        return jwt.decode(token, clave, algorithms=["ES256", "RS256"], audience="authenticated")
    except jwt.ExpiredSignatureError:
        raise ErrorNegocio("Tu sesión expiró; ingresa de nuevo.", 401)
    except Exception as e:
        # La causa real queda solo en el registro del servidor (nunca el token) para poder diagnosticar.
        log.warning("Token rechazado: %s: %s", type(e).__name__, e)
        raise ErrorNegocio("Necesitas ingresar con tu cuenta.", 401)


def usuario_actual(cred: HTTPAuthorizationCredentials | None = Depends(_esquema)) -> dict:
    if not cred or not cred.credentials:
        raise ErrorNegocio("Necesitas ingresar con tu cuenta.", 401)
    datos = decodificar(cred.credentials.strip())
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
