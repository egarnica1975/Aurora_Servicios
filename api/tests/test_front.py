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
    entrar(pagina, "t1@aurora.test")   # el administrador técnico aún tiene el botón de comprobación (sin bandeja)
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


# ---------- Etapa 3: bandeja, detalle e historia
def registrar_por_api(cliente_http, como, **o):
    d = {"cliente_id": "C1", "asunto": "Entrega incompleta", "canal": "correo",
         "fecha_recepcion": "2026-11-20T10:00:00-05:00", "responsable_id": "a1"}
    d.update(o)
    r = cliente_http.post("/solicitudes", json=d, headers=como("a1"))
    assert r.status_code == 201, r.text
    return r.json()["solicitud"]["ref"]


def test_bandeja_lista_detalle_e_historia(pagina, cliente_http, como):
    r1 = registrar_por_api(cliente_http, como, pedido_ref="P-1001")
    registrar_por_api(cliente_http, como, cliente_id="C2", asunto="Factura con valor distinto")
    cliente_http.post(f"/solicitudes/{r1}/reasignar", json={"responsable_id": "a2", "motivo": "Carga de trabajo"}, headers=como("c1"))
    entrar(pagina, "a1@aurora.test")
    pagina.wait_for_selector("#tabla tbody tr[data-ref]")
    assert pagina.locator("#tabla tbody tr").count() == 2
    assert "2 de 2 solicitudes registradas" in pagina.inner_text("#conteo")
    pagina.click(f"#tabla tr[data-ref='{r1}']")
    pagina.wait_for_selector("#detalle .linea")
    d = pagina.inner_text("#detalle")
    assert r1 in d and "Cliente Uno" in d and "P-1001" in d
    assert "Solicitud registrada con estado Abierta" in d
    assert "Agente Uno → Agente Dos" in d and "Motivo: Carga de trabajo" in d


def test_filtros_de_la_bandeja(pagina, cliente_http, como):
    registrar_por_api(cliente_http, como)
    registrar_por_api(cliente_http, como, cliente_id="C2")
    entrar(pagina, "a1@aurora.test")
    pagina.wait_for_selector("#tabla tbody tr[data-ref]")
    pagina.fill("[data-f=cliente]", "Dos")
    pagina.wait_for_function("document.querySelectorAll('#tabla tbody tr[data-ref]').length === 1")
    assert "1 de 2" in pagina.inner_text("#conteo")
    pagina.fill("[data-f=cliente]", "no existe este cliente")
    pagina.wait_for_selector("text=No hay solicitudes con esos filtros.")


def test_marca_de_responsable_ausente_y_anulada(pagina, cliente_http, como):
    r1 = registrar_por_api(cliente_http, como)
    r2 = registrar_por_api(cliente_http, como, cliente_id="C2")
    cliente_http.put("/colaboradores/a1/ausencia", json={"ausente": True}, headers=como("c1"))
    entrar(pagina, "c1@aurora.test")
    pagina.wait_for_selector("#tabla tbody tr[data-ref]")
    assert pagina.locator("text=sin responsable activo").count() == 2
    cliente_http.put("/colaboradores/a1/ausencia", json={"ausente": False}, headers=como("c1"))
    cliente_http.post(f"/solicitudes/{r2}/anular", json={"motivo": "Registrada por error"}, headers=como("c1"))
    pagina.reload(); entrar(pagina, "c1@aurora.test")
    pagina.wait_for_selector("#tabla tbody tr[data-ref]")
    assert pagina.locator("#tabla .chip.mal", has_text="Anulada").count() == 1
    pagina.click(f"#tabla tr[data-ref='{r2}']")
    pagina.wait_for_selector("text=Motivo de anulación")


def test_consulta_ve_pero_no_modifica(pagina, cliente_http, como):
    registrar_por_api(cliente_http, como)
    entrar(pagina, "v1@aurora.test")
    pagina.wait_for_selector("#tabla tbody tr[data-ref]")
    pagina.click("#tabla tbody tr[data-ref]")
    pagina.wait_for_selector("text=Tu rol es de consulta")


def test_administrador_tecnico_no_tiene_bandeja(pagina):
    entrar(pagina, "t1@aurora.test")
    pagina.wait_for_selector("nav.tabs")
    assert pagina.locator("#tabla").count() == 0
    assert "Bandeja" not in " ".join(pagina.locator("nav.tabs button").all_inner_texts())


# ---------- Etapa 4: registrar solicitudes
def llenar(pg, cliente="C1", canal="correo", asunto="Entrega incompleta", pedido=None, **extra):
    pg.wait_for_selector("form[data-form=registrar]")
    if cliente: pg.select_option("[name=cliente_id]", cliente)
    if canal: pg.select_option("[name=canal]", canal)
    pg.fill("[name=fecha_recepcion]", "2026-11-20T10:00")
    if asunto: pg.fill("[name=asunto]", asunto)
    if pedido: pg.fill("[name=pedido_ref]", pedido)
    for k, v in extra.items():
        pg.fill(f"[name={k}]", v)


def ir_a_registrar(pg, correo):
    entrar(pg, correo)
    pg.wait_for_selector("nav.tabs")
    pg.click("nav.tabs >> text=Registrar solicitud")


def test_registrar_muestra_la_referencia_y_queda_en_la_bandeja(pagina):
    ir_a_registrar(pagina, "a1@aurora.test")
    llenar(pagina, pedido="P-2001", contacto_nombre="Ana", contacto_medio="300 000 0000")
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector("#ref-nueva")
    ref = pagina.inner_text("#ref-nueva")
    assert ref.startswith("SOL-") and ref.endswith("-00001")
    pagina.click("text=Verla en la bandeja")
    pagina.wait_for_selector("#detalle .linea")
    assert ref in pagina.inner_text("#detalle") and "P-2001" in pagina.inner_text("#detalle")
    # cierre y reapertura: la solicitud sigue en la bandeja
    pagina.reload()
    entrar(pagina, "a1@aurora.test")
    pagina.wait_for_selector("#tabla tbody tr[data-ref]")
    assert ref in pagina.inner_text("#tabla")


def test_rechazo_del_servidor_conserva_el_borrador(pagina):
    ir_a_registrar(pagina, "a1@aurora.test")
    llenar(pagina, asunto="", contacto_nombre="Ana")           # falta el asunto y el medio de contacto
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector(".aviso-msg.error")
    assert "Falta el campo obligatorio: asunto" in pagina.inner_text(".aviso-msg")
    assert pagina.input_value("[name=contacto_nombre]") == "Ana"
    assert pagina.input_value("[name=cliente_id]") == "C1"
    pagina.fill("[name=asunto]", "Entrega incompleta")
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector(".aviso-msg.error")
    assert "completa ambos o ninguno" in pagina.inner_text(".aviso-msg")


def test_posible_duplicado_pide_confirmacion(pagina):
    ir_a_registrar(pagina, "a1@aurora.test")
    llenar(pagina, pedido="P-9")
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector("#ref-nueva")
    pagina.click("text=Registrar otra")
    llenar(pagina, pedido="P-9")
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector("#dup")
    assert "Posible duplicado" in pagina.inner_text("#dup")
    assert pagina.input_value("[name=pedido_ref]") == "P-9"
    pagina.click("text=Corregir")
    assert pagina.locator("#dup").count() == 0
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector("#dup")
    pagina.click("text=Registrar de todos modos")
    pagina.wait_for_selector("#ref-nueva")
    assert pagina.inner_text("#ref-nueva").endswith("-00002")


def test_falla_de_red_no_pierde_el_borrador(pagina):
    ir_a_registrar(pagina, "a1@aurora.test")
    llenar(pagina, pedido="P-5")
    pagina.route("**/solicitudes", lambda r: r.abort() if r.request.method == "POST" else r.continue_())
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector(".aviso-msg.error")
    assert "No se pudo guardar" in pagina.inner_text(".aviso-msg")
    assert pagina.input_value("[name=asunto]") == "Entrega incompleta" and pagina.input_value("[name=pedido_ref]") == "P-5"
    pagina.unroute("**/solicitudes")
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector("#ref-nueva")


def test_coordinador_elige_responsable_y_no_ve_ausentes(pagina, cliente_http, como):
    cliente_http.put("/colaboradores/a2/ausencia", json={"ausente": True}, headers=como("c1"))
    ir_a_registrar(pagina, "c1@aurora.test")
    pagina.wait_for_selector("form[data-form=registrar]")
    opciones_resp = pagina.locator("[name=responsable_id] option").all_inner_texts()
    assert "Agente Uno" in opciones_resp and "Agente Dos" not in opciones_resp
    llenar(pagina)
    pagina.select_option("[name=responsable_id]", "a1")
    pagina.click("form[data-form=registrar] button")
    pagina.wait_for_selector("#ref-nueva")


def test_agente_solo_se_ofrece_a_si_mismo(pagina):
    ir_a_registrar(pagina, "a2@aurora.test")
    pagina.wait_for_selector("form[data-form=registrar]")
    assert pagina.locator("[name=responsable_id] option").all_inner_texts() == ["Agente Dos"]


def test_consulta_no_tiene_registrar(pagina):
    entrar(pagina, "v1@aurora.test")
    pagina.wait_for_selector("nav.tabs")
    assert "Registrar solicitud" not in pagina.locator("nav.tabs button").all_inner_texts()
