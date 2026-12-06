"""Validación del token (JWT de Supabase Auth) y obtención de la persona autenticada."""
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import config
from app.datos import repositorio as repo
from app.datos.conexion import transaccion
from app.errores import ErrorNegocio

_jwks = None
# Declara el esquema «Bearer» para que la documentación interactiva (/docs) muestre el botón Authorize
_esquema = HTTPBearer(auto_error=False, description="Token que devuelve POST /auth/ingreso (solo el valor, sin la palabra Bearer)")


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
