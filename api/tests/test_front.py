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
    entrar(pagina, "t1@aurora.test")
    pagina.wait_for_selector("text=Personas y cuentas")

    def vencido(_):
        raise ErrorNegocio("Tu sesión expiró; ingresa de nuevo.", 401)
    monkeypatch.setattr(seguridad, "decodificar", vencido)
    pagina.click("nav.tabs >> text=Auditoría")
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


# ---------- Etapa 5: acciones sobre solicitudes y panel del coordinador
def abrir(pg, ref):
    pg.wait_for_selector("#tabla tbody tr[data-ref]")
    pg.click(f"#tabla tr[data-ref='{ref}']")
    pg.wait_for_selector("#detalle .linea")


def test_agente_actualiza_su_solicitud(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "a1@aurora.test")
    abrir(pagina, ref)
    pagina.select_option("[name=estado]", "En gestión")
    pagina.fill("[name=asunto]", "Entrega incompleta de resmas")
    pagina.click("form[data-form=editar] button")
    pagina.wait_for_selector("text=Cambios guardados.")
    d = pagina.inner_text("#detalle")
    assert "estado: Abierta → En gestión" in d and "Entrega incompleta de resmas" in d
    pagina.wait_for_selector(f"#tabla tr[data-ref='{ref}'] >> text=En gestión")


def test_agente_no_edita_la_de_otro(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "a2@aurora.test")
    abrir(pagina, ref)
    assert pagina.locator("form[data-form=editar]").count() == 0
    assert pagina.locator("text=Intentar reasignar").count() == 1


def test_sin_cambios_el_servidor_lo_dice(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "a1@aurora.test")
    abrir(pagina, ref)
    pagina.click("form[data-form=editar] button")
    pagina.wait_for_selector("#msg-detalle .aviso-msg.error")
    assert "No hay cambios para guardar" in pagina.inner_text("#msg-detalle")
    assert pagina.locator("#detalle .linea li").count() == 1       # lo mostrado no cambió


def test_conflicto_de_version_recarga_la_solicitud(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "a1@aurora.test")
    abrir(pagina, ref)
    # mientras la persona tiene la pantalla abierta, otra persona cambia la solicitud
    assert cliente_http.patch(f"/solicitudes/{ref}", json={"estado": "En gestión"}, headers=como("c1")).status_code == 200
    pagina.fill("[name=asunto]", "Cambio desde la pantalla vieja")
    pagina.click("form[data-form=editar] button")
    pagina.wait_for_selector("text=cambiaron mientras los editabas")
    assert pagina.input_value("[name=estado]") == "En gestión"      # se cargó la versión actual
    assert pagina.input_value("[name=asunto]") == "Entrega incompleta"


def test_coordinador_reasigna_con_motivo(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "c1@aurora.test")
    abrir(pagina, ref)
    pagina.select_option("[name=responsable_id]", "a2")
    pagina.click("form[data-form=reasignar] button")                 # sin motivo
    pagina.wait_for_selector("#msg-detalle .aviso-msg.error")
    assert "exige un motivo" in pagina.inner_text("#msg-detalle")
    pagina.fill("form[data-form=reasignar] [name=motivo]", "Carga de trabajo")
    pagina.click("form[data-form=reasignar] button")
    pagina.wait_for_selector("text=Solicitud reasignada.")
    d = pagina.inner_text("#detalle")
    assert "Agente Uno → Agente Dos" in d and "Motivo: Carga de trabajo" in d


def test_coordinador_anula_y_ya_no_hay_acciones(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "c1@aurora.test")
    abrir(pagina, ref)
    pagina.click("form[data-form=anular] button")
    pagina.wait_for_selector("#msg-detalle .aviso-msg.error")
    assert "exige un motivo" in pagina.inner_text("#msg-detalle")
    pagina.fill("form[data-form=anular] [name=motivo]", "Registrada por error")
    pagina.click("form[data-form=anular] button")
    pagina.wait_for_selector("text=Solicitud anulada.")
    assert "Registrada por error" in pagina.inner_text("#detalle")
    assert pagina.locator("form[data-form=editar], form[data-form=anular], form[data-form=reasignar]").count() == 0


def test_agente_asume_si_no_hay_responsable_activo_o_el_servidor_lo_rechaza(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "a2@aurora.test")
    abrir(pagina, ref)
    pagina.click("text=Intentar reasignar")
    pagina.wait_for_selector("#msg-detalle .aviso-msg.error")
    assert "Solo el coordinador reasigna" in pagina.inner_text("#msg-detalle")
    cliente_http.put("/colaboradores/a1/ausencia", json={"ausente": True}, headers=como("c1"))
    pagina.click("nav.tabs >> text=Bandeja")
    abrir(pagina, ref)
    pagina.click("text=Asumir la solicitud")
    pagina.wait_for_selector("text=Ahora eres el responsable")
    assert "Agente Dos" in pagina.inner_text("#detalle") and "sin responsable activo" not in pagina.inner_text("#detalle")


def test_panel_ausencia_y_lote(pagina, cliente_http, como):
    r1 = registrar_por_api(cliente_http, como)
    r2 = registrar_por_api(cliente_http, como, cliente_id="C2")
    entrar(pagina, "c1@aurora.test")
    pagina.wait_for_selector("nav.tabs")
    pagina.click("nav.tabs >> text=Panel del coordinador")
    pagina.wait_for_selector("text=Colaboradores")
    pagina.click("tr:has-text('Agente Uno') >> text=Marcar ausente")
    pagina.wait_for_selector("text=quedaron sin responsable activo")
    assert "Solicitudes sin responsable activo (2)" in pagina.inner_text("main")
    pagina.select_option("[name=responsable_id]", "a2")
    pagina.click("form[data-form=lote] button")                          # sin motivo: el servidor rechaza todo
    pagina.wait_for_selector("#msg-panel .aviso-msg.error")
    assert "exige un motivo" in pagina.inner_text("#msg-panel")
    assert "Solicitudes sin responsable activo (2)" in pagina.inner_text("main")
    pagina.fill("[name=motivo]", "Vacaciones")
    pagina.click("form[data-form=lote] button")
    pagina.wait_for_selector("text=2 solicitud(es) reasignadas.")
    assert "No hay solicitudes sin responsable activo." in pagina.inner_text("main")
    d = cliente_http.get(f"/solicitudes/{r1}", headers=como("c1")).json()
    assert d["solicitud"]["responsable_id"] == "a2" and d["historia"][-1]["motivo"] == "Vacaciones"


def test_consulta_no_ve_acciones(pagina, cliente_http, como):
    ref = registrar_por_api(cliente_http, como)
    entrar(pagina, "v1@aurora.test")
    abrir(pagina, ref)
    assert pagina.locator("#detalle form").count() == 0 and pagina.locator("#detalle button").count() == 0


# ---------- Etapa 6: administración técnica
def ir_a(pg, pestana):
    pg.wait_for_selector("nav.tabs")
    pg.click(f"nav.tabs >> text={pestana}")


def test_admin_crea_persona_y_cambia_rol(pagina):
    entrar(pagina, "t1@aurora.test")
    pagina.wait_for_selector("text=Personas y cuentas")
    pagina.fill("#u-id", "nuevo_a"); pagina.fill("#u-nombre", "Persona Nueva")
    pagina.fill("#u-correo", "nuevo_a@aurora.test")
    pagina.click("form[data-form=nuevo-usuario] button")                    # sin contraseña: el servidor rechaza
    pagina.wait_for_selector("#msg-admin .aviso-msg.error")
    assert "contraseña" in pagina.inner_text("#msg-admin")
    pagina.fill("#u-clave", "ClaveFicticia-123")
    pagina.click("form[data-form=nuevo-usuario] button")
    pagina.wait_for_selector("text=Persona y cuenta creadas.")
    fila = pagina.locator("tr[data-id=nuevo_a]")
    fila.locator("select").select_option("consulta")
    fila.locator("text=Cambiar rol").click()
    pagina.wait_for_selector("text=Rol actualizado.")
    assert pagina.locator("tr[data-id=nuevo_a] select").input_value() == "consulta"
    ir_a(pagina, "Auditoría")
    pagina.wait_for_selector("text=Alta de usuario")
    assert "Cambio de rol" in pagina.inner_text("main")


def test_admin_no_deja_sin_administrador(pagina, bd):
    entrar(pagina, "t1@aurora.test")
    pagina.wait_for_selector("text=Personas y cuentas")
    pagina.locator("tr[data-id=t2] >> text=Desactivar").click()
    pagina.wait_for_selector("text=Cuenta desactivada.")
    pagina.locator("tr[data-id=t1] >> text=Desactivar").click()            # la última administradora activa
    pagina.wait_for_selector("#msg-admin .aviso-msg.error")
    assert "al menos un administrador" in pagina.inner_text("#msg-admin")


def test_admin_importa_clientes_con_reporte(pagina):
    entrar(pagina, "t1@aurora.test")
    ir_a(pagina, "Respaldo y datos")
    pagina.wait_for_selector("text=Importar clientes")
    pagina.click("form[data-form=importar] button")                          # sin archivo
    assert "Elige un archivo" in pagina.inner_text("#msg-admin")
    csv = "id,nombre\nC9,Colegio Ficticio Nueve\n,Sin identificador\nC1,Cliente Uno Renombrado\n"
    pagina.set_input_files("#i-archivo", files=[{"name": "clientes.csv", "mimeType": "text/csv", "buffer": csv.encode("utf-8")}])
    pagina.click("form[data-form=importar] button")
    pagina.wait_for_selector("#informe-importacion >> text=1 nuevos, 1 actualizados, 1 rechazados.")
    assert "Fila 2: Falta el id o el nombre." in pagina.inner_text("#informe-importacion")


def test_admin_registra_respaldo(pagina):
    entrar(pagina, "t1@aurora.test")
    ir_a(pagina, "Respaldo y datos")
    pagina.wait_for_selector("text=Registrar un respaldo")
    pagina.fill("#r-det", "Volcado semanal de prueba")
    pagina.click("form[data-form=respaldo] button")
    pagina.wait_for_selector("text=Respaldo registrado.")
    assert "Volcado semanal de prueba" in pagina.inner_text("main")


def test_otros_roles_no_ven_administracion(pagina):
    entrar(pagina, "c1@aurora.test")
    pagina.wait_for_selector("nav.tabs")
    assert pagina.locator("nav.tabs button", has_text="Cuentas").count() == 0
    assert pagina.locator("nav.tabs button", has_text="Auditoría").count() == 0
