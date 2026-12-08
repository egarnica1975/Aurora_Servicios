"""Pruebas de contrato de los escenarios de H1 (v2-api-backend 4.1).
Una prueba por escenario cubierto; el nombre cita la capacidad de H1 y el escenario.
Contra PostgreSQL local con datos ficticios. Lo no cubierto en la V2 está en docs/verificacion-v2.md."""
import psycopg
import pytest

from tests.test_api import AHORA, nueva, registrar, sql


def ref_de(r):
    assert r.status_code == 201, r.text
    return r.json()["solicitud"]["ref"]


def reasignar(c, como, ref, a, motivo="Carga de trabajo", quien="c1"):
    return c.post(f"/solicitudes/{ref}/reasignar", json={"responsable_id": a, "motivo": motivo}, headers=como(quien))


# ---------- acceso-datos
def test_acceso_alta_de_usuario_exige_nombre_e_identificador(cliente_http, como):
    base = {"correo": "x@aurora.test", "rol": "agente", "clave_inicial": "Clave-inicial-9"}
    r = cliente_http.post("/usuarios", json={**base, "id": "x1"}, headers=como("t1"))
    assert r.status_code == 400 and "nombre" in r.json()["error"]
    r = cliente_http.post("/usuarios", json={**base, "nombre": "Persona X"}, headers=como("t1"))
    assert r.status_code == 400 and "identificador" in r.json()["error"]


def test_acceso_ingreso_sin_cuenta_propia(cliente_http):
    assert cliente_http.get("/solicitudes").status_code == 401
    assert cliente_http.post("/auth/ingreso", json={"correo": "nadie@aurora.test", "clave": "x"}).status_code == 401


def test_acceso_agente_registra_y_edita_lo_propio(cliente_http, como):
    s = registrar(cliente_http, como).json()["solicitud"]
    r = cliente_http.patch(f"/solicitudes/{s['ref']}", json={"estado": "En gestión", "version": s["version"]}, headers=como("a1"))
    assert r.status_code == 200


def test_acceso_coordinador_reasigna(cliente_http, como):
    assert reasignar(cliente_http, como, ref_de(registrar(cliente_http, como)), "a2").status_code == 200


def test_acceso_consulta_no_modifica_pero_ve(cliente_http, como):
    s = registrar(cliente_http, como).json()["solicitud"]
    assert cliente_http.patch(f"/solicitudes/{s['ref']}", json={"estado": "En gestión", "version": s["version"]}, headers=como("v1")).status_code == 403
    assert cliente_http.get(f"/solicitudes/{s['ref']}", headers=como("v1")).status_code == 200


def test_acceso_proveedor_no_ve_datos_de_clientes(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    assert cliente_http.get("/solicitudes", headers=como("t1")).status_code == 403
    assert cliente_http.get(f"/solicitudes/{ref}", headers=como("t1")).status_code == 403
    assert cliente_http.get("/auditoria", headers=como("t1")).status_code == 200      # sí gestiona cuentas y auditoría


def test_acceso_contacto_solo_nombre_y_medio(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como, contacto_nombre="Ana", contacto_medio="300 000 0000"))
    d = cliente_http.get(f"/solicitudes/{ref}", headers=como("a1")).json()["solicitud"]
    assert d["contacto_nombre"] == "Ana" and d["contacto_medio"] == "300 000 0000"
    assert registrar(cliente_http, como, contacto_nombre="Ana").status_code == 400    # falta el medio


def test_acceso_inicio_de_sesion_fallido_con_fecha_y_hora(cliente_http, bd):
    cliente_http.post("/auth/ingreso", json={"correo": "a1@aurora.test", "clave": "mala"})
    f = sql(bd, "select fecha, detalle from auditoria where accion='Inicio de sesión fallido'")
    assert len(f) == 1 and f[0][0] is not None and "a1@aurora.test" in f[0][1]


def test_acceso_cambio_de_rol_queda_en_auditoria(cliente_http, como, bd):
    assert cliente_http.put("/usuarios/a2/rol", json={"rol": "coordinador"}, headers=como("t1")).status_code == 200
    f = sql(bd, "select usuario_id, fecha, detalle from auditoria where accion='Cambio de rol'")
    assert f[0][0] == "t1" and f[0][1] is not None and "agente → coordinador" in f[0][2]


# ---------- asignacion
def test_asignacion_solicitud_sin_responsable_se_rechaza(cliente_http, como):
    assert registrar(cliente_http, como, responsable_id="").status_code == 400
    assert registrar(cliente_http, como, responsable_id=None).status_code == 400


def test_asignacion_un_solo_responsable(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    reasignar(cliente_http, como, ref, "a2")
    s = cliente_http.get(f"/solicitudes/{ref}", headers=como("c1")).json()["solicitud"]
    assert s["responsable_id"] == "a2"
    assert len(cliente_http.get("/solicitudes", params={"responsable_id": "a1"}, headers=como("c1")).json()["solicitudes"]) == 0


def test_asignacion_reasignacion_registrada_con_motivo(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    reasignar(cliente_http, como, ref, "a2", motivo="Experiencia con el cliente")
    h = cliente_http.get(f"/solicitudes/{ref}", headers=como("c1")).json()["historia"][-1]
    assert (h["usuario"], h["anterior"], h["nuevo"], h["motivo"]) == ("Coordinadora Uno", "Agente Uno", "Agente Dos", "Experiencia con el cliente")
    assert h["fecha"]


def test_asignacion_reasignacion_sin_motivo(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    assert reasignar(cliente_http, como, ref, "a2", motivo="").status_code == 400
    assert cliente_http.get(f"/solicitudes/{ref}", headers=como("c1")).json()["solicitud"]["responsable_id"] == "a1"


def test_asignacion_agente_ausente_lista_sin_responsable_activo(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    r = cliente_http.put("/colaboradores/a1/ausencia", json={"ausente": True}, headers=como("c1"))
    assert r.status_code == 200 and ref in r.json()["sin_responsable"]
    assert [s["ref"] for s in cliente_http.get("/solicitudes/sin-responsable-activo", headers=como("c1")).json()["solicitudes"]] == [ref]


def test_asignacion_reasignacion_por_lote_con_registro_propio(cliente_http, como):
    refs = [ref_de(registrar(cliente_http, como, cliente_id=c)) for c in ("C1", "C2")]
    cliente_http.put("/colaboradores/a1/ausencia", json={"ausente": True}, headers=como("c1"))
    r = cliente_http.post("/solicitudes/reasignar-lote", json={"refs": refs, "responsable_id": "a2", "motivo": "Vacaciones"}, headers=como("c1"))
    assert r.status_code == 200
    for ref in refs:
        d = cliente_http.get(f"/solicitudes/{ref}", headers=como("c1")).json()
        assert d["solicitud"]["responsable_id"] == "a2" and d["historia"][-1]["motivo"] == "Vacaciones"


def test_asignacion_agente_no_reasigna_la_ajena(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    r = reasignar(cliente_http, como, ref, "a2", quien="a2")
    assert r.status_code == 403 and "coordinador" in r.json()["error"]


# ---------- historial
def test_historial_cambio_de_estado(cliente_http, como):
    s = registrar(cliente_http, como).json()["solicitud"]
    cliente_http.patch(f"/solicitudes/{s['ref']}", json={"estado": "En gestión", "version": s["version"]}, headers=como("a1"))
    h = cliente_http.get(f"/solicitudes/{s['ref']}", headers=como("a1")).json()["historia"][-1]
    assert (h["campo"], h["anterior"], h["nuevo"], h["usuario"]) == ("estado", "Abierta", "En gestión", "Agente Uno") and h["fecha"]


def test_historial_se_crea_sin_registro_manual(cliente_http, como, bd):
    s = registrar(cliente_http, como).json()["solicitud"]
    with psycopg.connect(bd) as c:                       # cambio hecho directamente en la base, sin pasar por la API
        c.execute("select set_config('app.usuario_id','a1',true)")
        c.execute("update solicitud set asunto='Cambiado en la base' where ref=%s", (s["ref"],))
    assert "asunto" in [f[0] for f in sql(bd, "select campo from cambio where solicitud_ref=%s", s["ref"])]


def test_historial_no_se_edita_ni_se_borra(cliente_http, como, bd):
    ref = ref_de(registrar(cliente_http, como))
    for sentencia in ("update cambio set nuevo='x' where solicitud_ref=%s", "delete from cambio where solicitud_ref=%s"):
        with pytest.raises(psycopg.Error):
            sql(bd, sentencia, ref)
    for metodo in ("delete", "put"):
        assert getattr(cliente_http, metodo)(f"/solicitudes/{ref}/historia", headers=como("c1")).status_code in (404, 405)


def test_historial_anulacion_con_motivo_cuenta_en_la_cobertura(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    assert cliente_http.post(f"/solicitudes/{ref}/anular", json={"motivo": "Duplicada"}, headers=como("c1")).status_code == 200
    r = cliente_http.get("/solicitudes", headers=como("c1")).json()
    assert r["total"] == 1 and r["anuladas"] == 1 and r["solicitudes"][0]["anulada"] is True


def test_historial_reconstruir_dos_reasignaciones(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como))
    reasignar(cliente_http, como, ref, "a2")
    reasignar(cliente_http, como, ref, "a1", motivo="Regresa el titular")
    h = [x for x in cliente_http.get(f"/solicitudes/{ref}", headers=como("a1")).json()["historia"] if x["campo"] != "registro"]
    assert [(x["anterior"], x["nuevo"]) for x in h] == [("Agente Uno", "Agente Dos"), ("Agente Dos", "Agente Uno")]
    assert all(x["usuario"] and x["fecha"] for x in h)


# ---------- solicitudes
def test_solicitudes_referencia_al_guardar(cliente_http, como):
    assert ref_de(registrar(cliente_http, como)).startswith("SOL-")


def test_solicitudes_la_referencia_no_cambia_al_editar(cliente_http, como):
    s = registrar(cliente_http, como).json()["solicitud"]
    r = cliente_http.patch(f"/solicitudes/{s['ref']}", json={"asunto": "Otro asunto", "estado": "En gestión", "version": s["version"]}, headers=como("a1"))
    assert r.json()["solicitud"]["ref"] == s["ref"]


def test_solicitudes_dos_nunca_comparten_referencia(cliente_http, como):
    assert ref_de(registrar(cliente_http, como)) != ref_de(registrar(cliente_http, como, cliente_id="C2"))


def test_solicitudes_registro_completo_en_un_paso(cliente_http, como):
    s = registrar(cliente_http, como).json()["solicitud"]
    assert s["estado"] == "Abierta" and s["ref"]


def test_solicitudes_registro_posterior_al_contacto(cliente_http, como):
    s = registrar(cliente_http, como, fecha_recepcion="2026-11-18T09:30:00-05:00").json()["solicitud"]
    assert s["fecha_recepcion"] != s["fecha_registro"] and s["fecha_recepcion"].startswith("2026-11-18")


def test_solicitudes_falta_un_campo_obligatorio(cliente_http, como):
    r = registrar(cliente_http, como, asunto="")
    assert r.status_code == 400 and "asunto" in r.json()["error"]


def test_solicitudes_valor_fuera_de_la_lista(cliente_http, como):
    r = registrar(cliente_http, como, canal="paloma")
    assert r.status_code == 400 and "correo" in r.json()["error"]                    # ofrece los valores de la lista


def test_solicitudes_catalogo_de_estados_inicial(cliente_http, como):
    assert {"Abierta", "En gestión"} <= set(cliente_http.get("/catalogos", headers=como("a1")).json()["estados"])


def test_solicitudes_sin_pedido(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como, pedido_ref=None))
    assert cliente_http.get(f"/solicitudes/{ref}", headers=como("a1")).json()["solicitud"]["pedido_ref"] in (None, "")


def test_solicitudes_varias_del_mismo_pedido(cliente_http, como):
    a = ref_de(registrar(cliente_http, como, pedido_ref="PED1048"))
    b = ref_de(registrar(cliente_http, como, pedido_ref="PED1048", ignorar_duplicado=True))
    assert a != b
    assert {s["ref"] for s in cliente_http.get("/solicitudes", params={"pedido": "PED1048"}, headers=como("a1")).json()["solicitudes"]} == {a, b}


def test_solicitudes_buscar_por_pedido_muestra_estado_responsable_y_fechas(cliente_http, como):
    registrar(cliente_http, como, pedido_ref="PED1048")
    s = cliente_http.get("/solicitudes", params={"pedido": "PED1048"}, headers=como("a1")).json()["solicitudes"][0]
    assert s["estado"] == "Abierta" and s["responsable"] == "Agente Uno" and s["fecha_recepcion"] and s["fecha_registro"]


def test_solicitudes_aviso_de_posible_duplicado(cliente_http, como):
    ref = ref_de(registrar(cliente_http, como, pedido_ref="PED1048"))
    r = registrar(cliente_http, como, pedido_ref="PED1048")
    assert r.status_code == 409 and r.json()["requiere_confirmacion"] is True and ref in r.text


def test_peticion_que_omite_la_interfaz_sin_cliente_no_guarda_nada(cliente_http, como, bd):
    d = nueva(); d.pop("cliente_id")
    r = cliente_http.post("/solicitudes", json=d, headers=como("a1"))
    assert r.status_code == 400 and "cliente" in r.json()["error"]
    assert sql(bd, "select count(*) from solicitud")[0][0] == 0
