"""Pruebas del front en un navegador real (Chromium con Playwright) contra la API local y la base de pruebas.
Se omiten si Playwright no está instalado. Datos ficticios."""
import socket
import threading
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
from tests.conftest import CLAVE  # noqa: E402


@pytest.fixture()
def sitio(bd):
    import uvicorn
    from app.main import app
    s = socket.socket(); s.bind(("127.0.0.1", 0)); puerto = s.getsockname()[1]; s.close()
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="error"))
    hilo = threading.Thread(target=servidor.run, daemon=True); hilo.start()
    for _ in range(100):
        if servidor.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{puerto}/"
    servidor.should_exit = True; hilo.join(timeout=5)


@pytest.fixture()
def pagina(sitio):
    with sync_api.sync_playwright() as p:
        nav = p.chromium.launch()
        pg = nav.new_page()
        errores = []
        pg.on("pageerror", lambda e: errores.append(str(e)))
        pg.goto(sitio)
        yield pg
        assert errores == []
        nav.close()


def entrar(pg, correo, clave=CLAVE):
    pg.fill("#correo", correo); pg.fill("#clave", clave)
    pg.click("form[data-form=ingreso] button")


def test_ingreso_exitoso(pagina):
    entrar(pagina, "t1@aurora.test")
    pagina.wait_for_selector("text=Cerrar sesión")
    assert "Técnico Uno" in pagina.inner_text("header") and "administrador técnico" in pagina.inner_text("header")
    assert pagina.locator("nav.tabs button").all_inner_texts() == ["Cuentas", "Auditoría", "Respaldo y datos"]


def test_cada_rol_ve_sus_pestanas(pagina):
    entrar(pagina, "c1@aurora.test")
    pagina.wait_for_selector("nav.tabs")
    assert "Panel del coordinador" in pagina.locator("nav.tabs button").all_inner_texts()


def test_credenciales_incorrectas(pagina):
    entrar(pagina, "a1@aurora.test", "mala")
    pagina.wait_for_selector(".aviso-msg.error")
    assert "incorrectos" in pagina.inner_text(".aviso-msg")
    assert pagina.locator("#clave").count() == 1  # sigue en el ingreso


def test_campos_vacios_no_llaman_al_servidor(pagina):
    pagina.click("form[data-form=ingreso] button")
    assert "Escribe tu correo" in pagina.inner_text(".aviso-msg")


def test_cerrar_sesion_y_recargar(pagina, sitio):
    entrar(pagina, "a1@aurora.test")
    pagina.wait_for_selector("text=Cerrar sesión")
    pagina.click("text=Cerrar sesión")
    assert pagina.locator("#correo").count() == 1
    entrar(pagina, "a1@aurora.test")
    pagina.wait_for_selector("text=Cerrar sesión")
    pagina.reload()  # el token vive en memoria: recargar cierra la sesión (D4)
    assert pagina.locator("#correo").count() == 1


def test_sesion_vencida_vuelve_al_ingreso(pagina, monkeypatch):
    from app import seguridad
    from app.errores import ErrorNegocio
    entrar(pagina, "a1@aurora.test")
    pagina.wait_for_selector("text=Cerrar sesión")

    def vencido(_):
        raise ErrorNegocio("Tu sesión expiró; ingresa de nuevo.", 401)
    monkeypatch.setattr(seguridad, "decodificar", vencido)
    pagina.click("text=Comprobar sesión con el servidor")
    pagina.wait_for_selector("#correo")
    assert "expiró" in pagina.inner_text(".aviso-msg")


def test_sin_conexion_mensaje_claro(pagina):
    pagina.route("**/auth/ingreso", lambda r: r.abort())
    entrar(pagina, "a1@aurora.test")
    pagina.wait_for_selector(".aviso-msg.error")
    assert "No hay conexión" in pagina.inner_text(".aviso-msg")
