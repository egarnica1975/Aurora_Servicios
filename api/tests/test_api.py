"""Contratos de api-solicitudes y autenticacion (v2-api-backend). Datos ficticios."""
import psycopg
from tests.conftest import AUTH, CLAVE, token_de

AHORA = "2026-11-20T10:00:00-05:00"


def nueva(**o):
    d = {"cliente_id": "C1", "asunto": "Entrega incompleta", "canal": "correo",
         "fecha_recepcion": AHORA, "responsable_id": "a1"}
    d.update(o)
    return d


def registrar(c, como, quien="a1", **o):
    return c.post("/solicitudes", json=nueva(**o), headers=como(quien))


def sql(url, consulta, *p):
    with psycopg.connect(url) as c:
        return c.execute(consulta, p).fetchall()


# ---------- autenticación
def test_ingreso_correcto_y_yo(cliente_http, bd):
    r = cliente_http.post("/auth/ingreso", json={"correo": "a1@aurora.test", "clave": CLAVE})
    assert r.status_code == 200 and r.json()["usuario"]["rol"] == "agente"
    y = cliente_http.get("/yo", headers={"Authorization": "Bearer " + r.json()["token"]})
    assert y.json()["id"] == "a1"
    assert sql(bd, "select count(*) from auditoria where accion='Inicio de sesión'")[0][0] == 1


def test_ingreso_fallido_queda_en_auditoria(cliente_http, bd):
    r = cliente_http.post("/auth/ingreso", json={"correo": "a1@aurora.test", "clave": "mala"})
    assert r.status_code == 401 and "incorrectos" in r.json()["error"]
    assert sql(bd, "select count(*) from auditoria where accion='Inicio de sesión fallido'")[0][0] == 1


def test_sin_token_o_token_invalido(cliente_http):
    assert cliente_http.get("/yo").status_code == 401
    assert cliente_http.get("/yo", headers={"Authorization": "Bearer basura"}).status_code == 401


def test_token_expirado(cliente_http):
    t = token_de(AUTH["a1"], exp=1)
    r = cliente_http.get("/yo", headers={"Authorization": "Bearer " + t})
    assert r.status_code == 401 and "expiró" in r.json()["error"]


def test_cuenta_desactivada_sin_acceso(cliente_http, como, bd):
    assert cliente_http.post("/usuarios/a2/desactivar", headers=como("t1")).status_code == 200
    assert cliente_http.get("/yo", headers=como("a2")).status_code == 403
    r = cliente_http.post("/auth/ingreso", json={"correo": "a2@aurora.test", "clave": CLAVE})
    assert r.status_code == 403


def test_token_de_persona_no_registrada(cliente_http):
    import uuid
    r = cliente_http.get("/yo", headers={"Authorization": "Bearer " + token_de(str(uuid.uuid4()))})
    assert r.status_code == 403


# ---------- registro
def test_registrar_asigna_referencia_e_historia(cliente_http, como, bd):
    r = registrar(cliente_http, como)
    assert r.status_code == 201
    s = r.json()["solicitud"]
    assert s["ref"].startswith("SOL-") and s["ref"].endswith("-00001") and s["estado"] == "Abierta"
    assert sql(bd, "select campo, usuario_id from cambio where solicitud_ref=%s", s["ref"]) == [("registro", "a1")]
    r2 = registrar(cliente_http, como, cliente_id="C2")
    assert r2.json()["solicitud"]["ref"].endswith("-00002")


def test_registrar_campos_obligatorios(cliente_http, como):
    r = cliente_http.post("/solicitudes", json={"cliente_id": "C1"}, headers=como("a1"))
    assert r.status_code == 400 and "asunto" in r.json()["error"]


def test_registrar_rechazos(cliente_http, como):
    assert registrar(cliente_http, como, cliente_id="NOEXISTE").status_code == 400
    assert registrar(cliente_http, como, canal="paloma").status_code == 400
    assert registrar(cliente_http, como, responsable_id="v1").status_code == 400
    assert registrar(cliente_http, como, responsable_id="a2").status_code == 403  # agente por otro
    assert registrar(cliente_http, como, quien="v1").status_code == 403
    assert registrar(cliente_http, como, contacto_nombre="Ana").status_code == 400


def test_coordinador_registra_para_otro(cliente_http, como):
    assert registrar(cliente_http, como, quien="c1", responsable_id="a2").status_code == 201


def test_duplicado_cliente_pedido(cliente_http, como):
    assert registrar(cliente_http, como, pedido_ref="P-1").status_code == 201
    r = registrar(cliente_http, como, pedido_ref="P-1")
    assert r.status_code == 409 and r.json()["requiere_confirmacion"] is True
    assert registrar(cliente_http, como, pedido_ref="P-1", ignorar_duplicado=True).status_code == 201


def test_admin_tecnico_no_ve_contenido(cliente_http, como):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    assert cliente_http.get("/solicitudes", headers=como("t1")).status_code == 403
    assert cliente_http.get(f"/solicitudes/{ref}", headers=como("t1")).status_code == 403
    assert registrar(cliente_http, como, quien="t1").status_code == 403


# ---------- consulta
def test_buscar_y_detalle(cliente_http, como):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    registrar(cliente_http, como, quien="a2", responsable_id="a2", cliente_id="C2")
    assert len(cliente_http.get("/solicitudes", headers=como("v1")).json()["solicitudes"]) == 2
    f = cliente_http.get("/solicitudes", params={"responsable_id": "a2"}, headers=como("v1")).json()["solicitudes"]
    assert len(f) == 1
    d = cliente_http.get(f"/solicitudes/{ref}", headers=como("v1")).json()
    assert d["solicitud"]["ref"] == ref and d["historia"][0]["campo"] == "registro"
    assert cliente_http.get("/solicitudes/SOL-2026-99999", headers=como("v1")).status_code == 404


# ---------- edición
def test_editar_registra_historia(cliente_http, como, bd):
    s = registrar(cliente_http, como).json()["solicitud"]
    r = cliente_http.patch(f"/solicitudes/{s['ref']}", json={"estado": "En gestión", "version": s["version"]}, headers=como("a1"))
    assert r.status_code == 200 and r.json()["solicitud"]["estado"] == "En gestión"
    assert ("estado", "Abierta", "En gestión") in sql(bd, "select campo, anterior, nuevo from cambio where solicitud_ref=%s", s["ref"])


def test_editar_permisos_y_validaciones(cliente_http, como):
    s = registrar(cliente_http, como).json()["solicitud"]
    u = f"/solicitudes/{s['ref']}"
    assert cliente_http.patch(u, json={"estado": "En gestión"}, headers=como("a2")).status_code == 403
    assert cliente_http.patch(u, json={"estado": "En gestión"}, headers=como("v1")).status_code == 403
    assert cliente_http.patch(u, json={"estado": "Inventado"}, headers=como("a1")).status_code == 400
    assert cliente_http.patch(u, json={}, headers=como("a1")).status_code == 400
    assert cliente_http.patch(u, json={"estado": "En gestión"}, headers=como("c1")).status_code == 200


def test_conflicto_de_version(cliente_http, como):
    s = registrar(cliente_http, como).json()["solicitud"]
    u = f"/solicitudes/{s['ref']}"
    assert cliente_http.patch(u, json={"estado": "En gestión", "version": s["version"]}, headers=como("a1")).status_code == 200
    r = cliente_http.patch(u, json={"asunto": "Otro", "version": s["version"]}, headers=como("c1"))
    assert r.status_code == 409


# ---------- reasignación
def test_reasignar_solo_coordinador_con_motivo(cliente_http, como, bd):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    u = f"/solicitudes/{ref}/reasignar"
    assert cliente_http.post(u, json={"responsable_id": "a2", "motivo": "x"}, headers=como("a1")).status_code == 403
    assert cliente_http.post(u, json={"responsable_id": "a2"}, headers=como("c1")).status_code == 400
    assert cliente_http.post(u, json={"responsable_id": "v1", "motivo": "x"}, headers=como("c1")).status_code == 400
    assert cliente_http.post(u, json={"responsable_id": "a1", "motivo": "x"}, headers=como("c1")).status_code == 400
    assert cliente_http.post(u, json={"responsable_id": "zzz", "motivo": "x"}, headers=como("c1")).status_code == 400
    r = cliente_http.post(u, json={"responsable_id": "a2", "motivo": "Carga de trabajo"}, headers=como("c1"))
    assert r.status_code == 200 and r.json()["solicitud"]["responsable_id"] == "a2"
    assert sql(bd, "select anterior, nuevo, motivo, usuario_id from cambio where solicitud_ref=%s and campo='responsable'", ref) == [("Agente Uno", "Agente Dos", "Carga de trabajo", "c1")]


def test_reasignar_a_ausente_se_rechaza(cliente_http, como):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    assert cliente_http.put("/colaboradores/a2/ausencia", json={"ausente": True}, headers=como("c1")).status_code == 200
    r = cliente_http.post(f"/solicitudes/{ref}/reasignar", json={"responsable_id": "a2", "motivo": "x"}, headers=como("c1"))
    assert r.status_code == 400 and "ausente" in r.json()["error"]


def test_asumir_solo_sin_responsable_activo(cliente_http, como, bd):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    u = f"/solicitudes/{ref}/asumir"
    assert cliente_http.post(u, headers=como("a2")).status_code == 403   # responsable activo
    r = cliente_http.put("/colaboradores/a1/ausencia", json={"ausente": True}, headers=como("c1"))
    assert r.json()["sin_responsable"] == [ref]
    assert [s["ref"] for s in cliente_http.get("/solicitudes/sin-responsable-activo", headers=como("a2")).json()["solicitudes"]] == [ref]
    ok = cliente_http.post(u, headers=como("a2"))
    assert ok.status_code == 200 and ok.json()["solicitud"]["responsable_id"] == "a2"
    assert sql(bd, "select usuario_id, motivo from cambio where solicitud_ref=%s and campo='responsable'", ref)[0][0] == "a2"


def test_ausencia_solo_coordinador(cliente_http, como):
    assert cliente_http.put("/colaboradores/a1/ausencia", json={"ausente": True}, headers=como("a1")).status_code == 403
    assert cliente_http.put("/colaboradores/v1/ausencia", json={"ausente": True}, headers=como("c1")).status_code == 400


def test_lote_todo_o_nada(cliente_http, como):
    r1 = registrar(cliente_http, como).json()["solicitud"]["ref"]
    r2 = registrar(cliente_http, como, cliente_id="C2").json()["solicitud"]["ref"]
    u = "/solicitudes/reasignar-lote"
    assert cliente_http.post(u, json={"refs": [r1, r2], "responsable_id": "a2", "motivo": "x"}, headers=como("a1")).status_code == 403
    assert cliente_http.post(u, json={"refs": [], "responsable_id": "a2", "motivo": "x"}, headers=como("c1")).status_code == 400
    assert cliente_http.post(u, json={"refs": [r1, "SOL-2026-99999"], "responsable_id": "a2", "motivo": "x"}, headers=como("c1")).status_code == 404
    assert cliente_http.get(f"/solicitudes/{r1}", headers=como("c1")).json()["solicitud"]["responsable_id"] == "a1"  # nada cambió
    ok = cliente_http.post(u, json={"refs": [r1, r2], "responsable_id": "a2", "motivo": "Vacaciones"}, headers=como("c1"))
    assert ok.status_code == 200 and ok.json()["reasignadas"] == 2


# ---------- anulación
def test_anular(cliente_http, como, bd):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    u = f"/solicitudes/{ref}/anular"
    assert cliente_http.post(u, json={"motivo": "Error"}, headers=como("a1")).status_code == 403
    assert cliente_http.post(u, json={}, headers=como("c1")).status_code == 400
    r = cliente_http.post(u, json={"motivo": "Registrada por error"}, headers=como("c1"))
    assert r.status_code == 200 and r.json()["solicitud"]["anulada"] is True
    assert cliente_http.post(u, json={"motivo": "otra vez"}, headers=como("c1")).status_code == 409
    assert cliente_http.patch(f"/solicitudes/{ref}", json={"estado": "En gestión"}, headers=como("c1")).status_code == 409
    assert sql(bd, "select count(*) from solicitud where ref=%s", ref)[0][0] == 1  # nunca se borra


def test_no_existe_endpoint_de_borrado(cliente_http, como):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    assert cliente_http.delete(f"/solicitudes/{ref}", headers=como("c1")).status_code == 405


# ---------- clientes
def test_importar_clientes_json_y_csv(cliente_http, como):
    csv = "id;nombre\nC3;Colegio Tres\nC1;Cliente Uno Renombrado\n;sin id\n"
    r = cliente_http.post("/clientes/importar", json={"texto": csv}, headers=como("t1"))
    assert r.status_code == 200
    b = r.json()
    assert (b["nuevos"], b["actualizados"], len(b["rechazados"])) == (1, 1, 1)
    j = '[{"id":"C4","nombre":"Papelería Cuatro"}]'
    assert cliente_http.post("/clientes/importar", json={"texto": j}, headers=como("t1")).json()["nuevos"] == 1
    assert cliente_http.post("/clientes/importar", json={"texto": j}, headers=como("c1")).status_code == 403
    assert cliente_http.post("/clientes/importar", json={"texto": "[roto"}, headers=como("t1")).status_code == 400
    assert len(cliente_http.get("/clientes", headers=como("a1")).json()["clientes"]) == 4


# ---------- usuarios y roles
def test_crear_usuario(cliente_http, como, proveedor):
    d = {"id": "a3", "nombre": "Agente Tres", "correo": "a3@aurora.test", "rol": "agente", "clave_inicial": "Clave-inicial-9"}
    assert cliente_http.post("/usuarios", json=d, headers=como("c1")).status_code == 403
    assert cliente_http.post("/usuarios", json=d, headers=como("t1")).status_code == 201
    assert cliente_http.post("/usuarios", json=d, headers=como("t1")).status_code == 409
    r = cliente_http.post("/auth/ingreso", json={"correo": "a3@aurora.test", "clave": "Clave-inicial-9"})
    assert r.status_code == 200 and r.json()["usuario"]["id"] == "a3"


def test_ultimo_administrador(cliente_http, como):
    assert cliente_http.put("/usuarios/t2/rol", json={"rol": "agente"}, headers=como("t1")).status_code == 200
    assert cliente_http.put("/usuarios/t1/rol", json={"rol": "agente"}, headers=como("t1")).status_code == 409
    assert cliente_http.post("/usuarios/t1/desactivar", headers=como("t1")).status_code == 409


def test_desactivar_conserva_historia(cliente_http, como, bd, proveedor):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    assert cliente_http.post("/usuarios/a1/desactivar", headers=como("t1")).status_code == 200
    assert AUTH["a1"] in proveedor.desactivadas
    assert sql(bd, "select count(*) from cambio where usuario_id='a1' and solicitud_ref=%s", ref)[0][0] == 1
    assert sql(bd, "select activo from colaborador where id='a1'")[0][0] is False


# ---------- auditoría y respaldos
def test_auditoria_solo_tecnico(cliente_http, como):
    cliente_http.post("/usuarios/a2/desactivar", headers=como("t1"))
    r = cliente_http.get("/auditoria", headers=como("t1"))
    assert r.status_code == 200 and any(a["accion"] == "Desactivar cuenta" for a in r.json()["auditoria"])
    assert cliente_http.get("/auditoria", headers=como("c1")).status_code == 403


def test_respaldos(cliente_http, como):
    assert cliente_http.post("/respaldos", json={"tipo": "volcado", "resultado": "exitoso", "detalle": "semanal"}, headers=como("t1")).status_code == 201
    assert cliente_http.post("/respaldos", json={"tipo": "x", "resultado": "exitoso"}, headers=como("t1")).status_code == 400
    assert cliente_http.post("/respaldos", json={"tipo": "volcado", "resultado": "exitoso"}, headers=como("a1")).status_code == 403
    assert len(cliente_http.get("/respaldos", headers=como("t1")).json()["respaldos"]) == 1


# ---------- errores
def test_errores_en_espanol_sin_detalle_tecnico(cliente_http, como):
    r = cliente_http.post("/solicitudes", content="no es json", headers={**como("a1"), "Content-Type": "application/json"})
    assert r.status_code == 422 and "Datos no válidos" in r.json()["error"]
    assert cliente_http.get("/salud").json() == {"estado": "ok"}


def test_token_firmado_con_clave_asimetrica(cliente_http, monkeypatch):
    """Proyectos nuevos de Supabase: ES256 verificado con la clave pública (JWKS), aun si hay secreto HS256 configurado."""
    import time
    import jwt
    from cryptography.hazmat.primitives.asymmetric import ec
    from app import seguridad
    privada = ec.generate_private_key(ec.SECP256R1())

    class Jwks:
        def get_signing_key_from_jwt(self, _):
            return type("K", (), {"key": privada.public_key()})()
    monkeypatch.setattr(seguridad, "_jwks", Jwks())
    t = jwt.encode({"sub": AUTH["a1"], "aud": "authenticated", "exp": int(time.time()) + 600}, privada,
                   algorithm="ES256", headers={"kid": "k1"})
    assert cliente_http.get("/yo", headers={"Authorization": "Bearer " + t}).json()["id"] == "a1"
    otra = ec.generate_private_key(ec.SECP256R1())
    mala = jwt.encode({"sub": AUTH["a1"], "aud": "authenticated", "exp": int(time.time()) + 600}, otra, algorithm="ES256")
    assert cliente_http.get("/yo", headers={"Authorization": "Bearer " + mala}).status_code == 401


def test_la_api_entrega_el_front(cliente_http):
    r = cliente_http.get("/")
    assert r.status_code == 200 and '<div id="app">' in r.text
    assert cliente_http.get("/estilos.css").status_code == 200
    assert cliente_http.get("/js/ui.js").status_code == 200
    assert cliente_http.get("/salud").json() == {"estado": "ok"}  # la API conserva prioridad


def test_asignar_cuenta_a_persona_existente(cliente_http, como, bd):
    with psycopg.connect(bd, autocommit=True) as c:
        c.execute("insert into colaborador(id,nombre,rol) values ('m1','Marta Demo','coordinador')")
    u = "/usuarios/m1/cuenta"
    cuerpo = {"correo": "m1@aurora.test", "clave_inicial": "Clave-inicial-9"}
    assert cliente_http.post(u, json=cuerpo, headers=como("c1")).status_code == 403
    assert cliente_http.post("/usuarios/nadie/cuenta", json=cuerpo, headers=como("t1")).status_code == 404
    assert cliente_http.post(u, json=cuerpo, headers=como("t1")).status_code == 200
    assert cliente_http.post(u, json=cuerpo, headers=como("t1")).status_code == 409   # ya tiene cuenta
    r = cliente_http.post("/auth/ingreso", json={"correo": "m1@aurora.test", "clave": "Clave-inicial-9"})
    assert r.status_code == 200 and r.json()["usuario"]["rol"] == "coordinador"


def test_lista_con_totales_y_ausencia_del_responsable(cliente_http, como):
    ref = registrar(cliente_http, como).json()["solicitud"]["ref"]
    cliente_http.post(f"/solicitudes/{ref}/anular", json={"motivo": "Prueba"}, headers=como("c1"))
    registrar(cliente_http, como, cliente_id="C2")
    d = cliente_http.get("/solicitudes", params={"estado": "Abierta"}, headers=como("v1")).json()
    assert (len(d["solicitudes"]), d["total"], d["anuladas"], d["limite"]) == (1, 2, 1, 200)
    assert d["solicitudes"][0]["responsable_ausente"] is False


def test_catalogos_y_privacidad_de_colaboradores(cliente_http, como):
    assert cliente_http.get("/catalogos", headers=como("a1")).json() == {"canales": ["correo", "mensajería", "teléfono"], "estados": ["Abierta", "En gestión"]}
    visto_por_agente = cliente_http.get("/colaboradores", headers=como("a1")).json()["colaboradores"][0]
    assert "correo" not in visto_por_agente and "con_cuenta" not in visto_por_agente
    assert "correo" in cliente_http.get("/colaboradores", headers=como("t1")).json()["colaboradores"][0]


# ---------- escenarios que faltaban para cerrar la verificación (etapa 7)
def test_error_interno_mensaje_general_y_detalle_solo_en_el_registro(cliente_http, como, monkeypatch, caplog):
    from app.datos import repositorio

    def falla(_cur):
        raise RuntimeError("detalle-tecnico-secreto: tabla X")
    monkeypatch.setattr(repositorio, "listar_clientes", falla)
    r = cliente_http.get("/clientes", headers=como("a1"))
    assert r.status_code == 500
    assert "detalle-tecnico-secreto" not in r.text and "Ocurrió un problema" in r.json()["error"]
    assert "detalle-tecnico-secreto" in caplog.text            # el detalle queda solo en el registro del servidor


def test_registros_simultaneos_referencias_distintas(cliente_http, como, bd):
    from concurrent.futures import ThreadPoolExecutor
    cab = como("a1")
    with ThreadPoolExecutor(max_workers=8) as ex:
        res = list(ex.map(lambda i: cliente_http.post("/solicitudes", json=nueva(asunto=f"Caso simultáneo {i}", pedido_ref=f"P-{i}"), headers=cab), range(8)))
    assert [r.status_code for r in res] == [201] * 8, [r.text for r in res if r.status_code != 201]
    refs = {r.json()["solicitud"]["ref"] for r in res}
    assert len(refs) == 8                                         # ninguna referencia repetida
    assert sql(bd, "select count(*) from solicitud")[0][0] == 8   # ninguna se perdió


def test_segunda_capa_la_base_oculta_el_contenido_al_administrador_tecnico(cliente_http, como, bd):
    """D-14: aunque un error de código llegara a consultar la tabla, la base no entrega el contenido a ese rol."""
    from app.datos.conexion import transaccion
    registrar(cliente_http, como)
    tecnico = {"id": "t1", "rol": "administrador técnico"}
    with transaccion(tecnico) as cur:
        cur.execute("select count(*) as n from solicitud")
        assert cur.fetchone()["n"] == 0
        cur.execute("select count(*) as n from cambio")
        assert cur.fetchone()["n"] == 0
    with transaccion({"id": "a1", "rol": "agente"}) as cur:
        cur.execute("select count(*) as n from solicitud")
        assert cur.fetchone()["n"] == 1
