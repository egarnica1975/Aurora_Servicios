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
