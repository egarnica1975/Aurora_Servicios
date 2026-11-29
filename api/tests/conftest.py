"""Pruebas de contrato de la API contra una base PostgreSQL local (no Supabase).
Requiere un PostgreSQL accesible en PG_ADMIN (por defecto el local de desarrollo) y psql en el PATH.
Todos los datos son ficticios."""
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import jwt
import psycopg
import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "api"))

PG_ADMIN = os.environ.get("PG_ADMIN", "host=/tmp port=5433 user=postgres")
SECRETO = "secreto-solo-para-pruebas-0123456789abcdef"
CLAVE = "clave-de-prueba-1"

USUARIOS = {  # id: (nombre, rol)
    "a1": ("Agente Uno", "agente"), "a2": ("Agente Dos", "agente"),
    "c1": ("Coordinadora Uno", "coordinador"), "v1": ("Consulta Uno", "consulta"),
    "t1": ("Técnico Uno", "administrador técnico"), "t2": ("Técnico Dos", "administrador técnico"),
}
AUTH = {i: str(uuid.uuid4()) for i in USUARIOS}


class ProveedorFalso:
    def __init__(self):
        self.cuentas = {f"{i}@aurora.test": (CLAVE, AUTH[i]) for i in USUARIOS}
        self.desactivadas = []

    def iniciar_sesion(self, correo, clave):
        from app.errores import ErrorNegocio
        c = self.cuentas.get(correo)
        if not c or c[0] != clave:
            raise ErrorNegocio("Correo o contraseña incorrectos.", 401)
        return c[1], token_de(c[1])

    def crear_cuenta(self, correo, clave):
        from app.errores import ErrorNegocio
        if correo in self.cuentas:
            raise ErrorNegocio("No se pudo crear la cuenta de ingreso.", 400)
        nuevo = str(uuid.uuid4())
        self.cuentas[correo] = (clave, nuevo)
        return nuevo

    def desactivar_cuenta(self, auth_user_id):
        self.desactivadas.append(auth_user_id)


def token_de(auth_id, **extra):
    carga = {"sub": auth_id, "aud": "authenticated", "exp": int(time.time()) + 3600, **extra}
    return jwt.encode(carga, SECRETO, algorithm="HS256")


@pytest.fixture(scope="session")
def nombre_bd():
    nombre = f"aurora_api_{os.getpid()}"
    with psycopg.connect(PG_ADMIN + " dbname=postgres", autocommit=True) as c:
        c.execute(f'drop database if exists "{nombre}"')
        c.execute(f'create database "{nombre}"')
    yield nombre
    with psycopg.connect(PG_ADMIN + " dbname=postgres", autocommit=True) as c:
        c.execute(f'drop database if exists "{nombre}" with (force)')


@pytest.fixture(scope="session")
def url(nombre_bd):
    cadena = f"{PG_ADMIN} dbname={nombre_bd}"
    with psycopg.connect(PG_ADMIN + " dbname=postgres", autocommit=True) as c:
        for r in ("anon", "authenticated"):
            c.execute(f"do $$ begin if not exists (select 1 from pg_roles where rolname='{r}') then create role {r} nologin; end if; end $$")
    r = subprocess.run([str(RAIZ / "supabase" / "migrar.sh"), cadena], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return cadena


@pytest.fixture(scope="session")
def proveedor():
    return ProveedorFalso()


@pytest.fixture()
def bd(url, proveedor, monkeypatch):
    """Base limpia de datos en cada prueba (el historial se vacía con TRUNCATE del propietario, solo en pruebas)."""
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRETO)
    from app import identidad
    monkeypatch.setattr(identidad, "_proveedor", proveedor)
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("alter table solicitud disable trigger all; alter table cambio disable trigger all; alter table auditoria disable trigger all")
        c.execute("truncate cambio, solicitud, auditoria, colaborador, cliente restart identity cascade")
        c.execute("truncate contador_referencia")
        c.execute("alter table solicitud enable trigger all; alter table cambio enable trigger all; alter table auditoria enable trigger all")
        for i, (n, rol) in USUARIOS.items():
            c.execute("insert into colaborador(id,nombre,rol,auth_user_id,correo) values (%s,%s,%s,%s,%s)",
                      (i, n, rol, AUTH[i], f"{i}@aurora.test"))
        c.execute("insert into cliente values ('C1','Cliente Uno'),('C2','Cliente Dos')")
    proveedor.desactivadas.clear()
    return url


@pytest.fixture()
def cliente_http(bd):
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def como(cliente_http):
    def _como(id_):
        return {"Authorization": f"Bearer {token_de(AUTH[id_])}"}
    return _como
