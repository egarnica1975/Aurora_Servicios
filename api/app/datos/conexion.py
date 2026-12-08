"""Conexión y transacciones. Cada transacción asume el rol aurora_app y fija el contexto
(usuario, motivo, rol) que las reglas de la base de datos usan para generar la historia."""
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app import config


@contextmanager
def transaccion(usuario: dict | None = None, motivo: str | None = None):
    url = config.database_url()
    with psycopg.connect(url, row_factory=dict_row, autocommit=False, prepare_threshold=None, **config.opciones_conexion(url)) as conn:
        with conn.cursor() as cur:
            cur.execute("set local role aurora_app")
            cur.execute(
                "select set_config('app.usuario_id', %s, true), set_config('app.motivo', %s, true), "
                "set_config('app.rol', %s, true)",
                (usuario["id"] if usuario else "", motivo or "", usuario["rol"] if usuario else ""),
            )
            yield cur
