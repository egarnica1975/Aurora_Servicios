import os


def database_url() -> str:
    v = os.environ.get("DATABASE_URL")
    if not v:
        raise RuntimeError("Falta la variable de entorno DATABASE_URL")
    return v


def jwt_secret() -> str | None:
    return os.environ.get("SUPABASE_JWT_SECRET") or None


def supabase_url() -> str | None:
    return os.environ.get("SUPABASE_URL") or None


def forzar_https() -> bool:
    """En el despliegue (FORZAR_HTTPS=1) la API redirige a HTTPS si el proxy indica que la petición llegó por HTTP."""
    return os.environ.get("FORZAR_HTTPS", "") == "1"


def opciones_conexion(url: str) -> dict:
    """Conexión cifrada a la base: exige TLS salvo que la base sea local (pruebas) o la cadena ya indique sslmode."""
    from urllib.parse import urlparse
    if "sslmode=" in url or url.startswith("host=") or " host=" in url:
        return {}
    host = (urlparse(url).hostname or "").lower()
    if host in ("", "localhost", "127.0.0.1", "::1") or host.startswith("/"):
        return {}
    return {"sslmode": "require"}
