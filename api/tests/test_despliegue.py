"""Escenarios de v2-despliegue que se pueden probar sin Vercel: conexión cifrada, HTTPS, observabilidad y secretos."""
import logging
import re
import subprocess

from app import config
from tests.test_api import nueva, registrar


# ---------- Conexión cifrada
def test_la_conexion_a_supabase_exige_tls():
    pooler = "postgresql://postgres.abc:clave@aws-0-us-east-1.pooler.supabase.com:6543/postgres"
    assert config.opciones_conexion(pooler) == {"sslmode": "require"}


def test_la_base_local_y_el_sslmode_explicito_se_respetan():
    assert config.opciones_conexion("postgresql://u:p@localhost:5432/aurora") == {}
    assert config.opciones_conexion("host=/tmp port=5433 user=postgres dbname=x") == {}
    assert config.opciones_conexion("postgresql://u:p@db.ejemplo.com/x?sslmode=verify-full") == {}


# ---------- Petición sin cifrado
def test_http_se_redirige_a_https_en_el_despliegue(cliente_http, monkeypatch):
    monkeypatch.setenv("FORZAR_HTTPS", "1")
    r = cliente_http.get("/salud", headers={"x-forwarded-proto": "http"}, follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"].startswith("https://")
    ok = cliente_http.get("/salud", headers={"x-forwarded-proto": "https"})
    assert ok.status_code == 200 and "max-age" in ok.headers["strict-transport-security"]


def test_sin_forzar_https_no_redirige_en_local(cliente_http):
    assert cliente_http.get("/salud", headers={"x-forwarded-proto": "http"}, follow_redirects=False).status_code == 200


# ---------- Observabilidad mínima
def test_el_registro_dice_momento_y_tipo_de_error_sin_datos_de_clientes(cliente_http, como, caplog):
    caplog.set_level(logging.INFO, logger="aurora")
    r = registrar(cliente_http, como, asunto="Reclamo de Maria Perez 3001234567", contacto_nombre="Maria Perez", contacto_medio="3001234567")
    assert r.status_code == 201
    cliente_http.get("/solicitudes", params={"cliente": "Maria Perez"}, headers=como("a1"))
    cliente_http.post("/solicitudes", json={"cliente_id": "C1"}, headers=como("a1"))           # 400
    lineas = [x for x in caplog.records if x.name == "aurora" and x.getMessage().startswith("peticion")]
    texto = " ".join(x.getMessage() for x in lineas)
    assert "metodo=POST ruta=/solicitudes estado=201" in texto and "metodo=POST ruta=/solicitudes estado=400" in texto
    assert all("ms=" in x.getMessage() and x.created for x in lineas)                           # momento y duración
    for dato in ("Maria", "Perez", "3001234567", "Reclamo"):
        assert dato not in caplog.text


def test_un_error_del_servidor_queda_como_aviso_con_su_tipo(cliente_http, como, monkeypatch, caplog):
    from app.datos import repositorio
    monkeypatch.setattr(repositorio, "listar_clientes", lambda _c: (_ for _ in ()).throw(RuntimeError("falla simulada")))
    caplog.set_level(logging.INFO, logger="aurora")
    assert cliente_http.get("/clientes", headers=como("a1")).status_code == 500
    assert any(x.levelno == logging.WARNING and "estado=500" in x.getMessage() and "ruta=/clientes" in x.getMessage() for x in caplog.records)


def test_salud_bd_mide_la_conexion_sin_datos(cliente_http, bd):
    r = cliente_http.get("/salud/bd")
    assert r.status_code == 200 and r.json()["bd"] == "ok" and set(r.json()) == {"estado", "bd", "ms"}


def test_salud_bd_sin_conexion_responde_503_sin_detalle(cliente_http, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://x:y@127.0.0.1:1/nada")
    r = cliente_http.get("/salud/bd")
    assert r.status_code == 503 and "postgresql" not in r.text


# ---------- Secreto en el código
PATRONES = {
    "token JWT": re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}"),
    "clave secreta de Supabase": re.compile(r"sb_secret_[A-Za-z0-9_-]{10,}"),
    "cadena de conexión con contraseña": re.compile(r"postgres(?:ql)?://[^:\s/<>]+:(?![<$])[^@\s<>]{3,}@(?!localhost|127\.0\.0\.1)[\w.-]+"),
    "clave privada": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "variable secreta con valor": re.compile(r"(?:SERVICE_ROLE_KEY|JWT_SECRET|ANON_KEY|DATABASE_URL)\s*=\s*(?!\S*[<$({])[^\s#]{8,}"),
}


def buscar_secretos(texto: str) -> list[str]:
    return [nombre for nombre, p in PATRONES.items() if p.search(texto)]


def test_el_escaneo_detecta_un_secreto_en_un_archivo():
    falso = "SUPABASE_SERVICE_ROLE_KEY=" + "sb_secret_" + "A1b2C3d4E5f6G7h8"      # construido aquí para no dejar el patrón en el repositorio
    assert "clave secreta de Supabase" in buscar_secretos(falso)
    assert "token JWT" in buscar_secretos("x = 'eyJ" + "a" * 24 + "." + "b" * 24 + "." + "c" * 12 + "'")
    assert "cadena de conexión con contraseña" in buscar_secretos("postgresql://postgres.abc:" + "Contra123@aws-0.pooler.supabase.com:6543/postgres")
    assert buscar_secretos("DATABASE_URL=postgresql://postgres.<ref>:<contraseña>@<host>:5432/postgres") == []


def test_el_repositorio_no_contiene_secretos():
    from tests.conftest import RAIZ
    archivos = subprocess.run(["git", "ls-files", "-z"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.split("\0")
    hallazgos = []
    for f in filter(None, archivos):
        if f.endswith((".png", ".jpg", ".ico", ".xlsx", ".zip", ".pdf")) or f == "api/tests/test_despliegue.py":
            continue
        ruta = RAIZ / f
        if not ruta.is_file():                                   # enlaces a carpetas (por ejemplo .claude/skills)
            continue
        try:
            texto = ruta.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        hallazgos += [f"{f}: {n}" for n in buscar_secretos(texto)]
    assert hallazgos == []
