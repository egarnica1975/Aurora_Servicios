"""Consultas parametrizadas. No contiene reglas de negocio."""
from app.errores import ErrorNegocio

COL_SOL = ("s.ref, s.cliente_id, c.nombre as cliente, s.contacto_nombre, s.contacto_medio, s.pedido_ref, s.asunto, s.canal, "
           "s.estado, s.responsable_id, r.nombre as responsable, r.ausente as responsable_ausente, s.fecha_recepcion, s.fecha_registro, s.registrada_por, "
           "s.anulada, s.motivo_anulacion, s.origen, s.version")
DESDE_SOL = ("from solicitud s join cliente c on c.id = s.cliente_id join colaborador r on r.id = s.responsable_id")
EDITABLES = {"cliente_id", "pedido_ref", "asunto", "canal", "estado", "responsable_id", "anulada", "motivo_anulacion"}


def catalogo(cur, tabla: str) -> set:
    assert tabla in ("canal", "estado")
    cur.execute(f"select nombre from {tabla}")
    return {r["nombre"] for r in cur.fetchall()}


def colaborador(cur, id_: str):
    cur.execute("select id, nombre, correo, rol, ausente, activo, auth_user_id from colaborador where id = %s", (id_,))
    return cur.fetchone()


def colaborador_por_auth(cur, auth_id):
    cur.execute("select id, nombre, correo, rol, ausente, activo, auth_user_id from colaborador where auth_user_id = %s", (auth_id,))
    return cur.fetchone()


def listar_colaboradores(cur):
    cur.execute("select id, nombre, correo, rol, ausente, activo, (auth_user_id is not null) as con_cuenta "
                "from colaborador order by nombre")
    return cur.fetchall()


def contar_admin_activos(cur) -> int:
    cur.execute("select count(*) as n from colaborador where rol = 'administrador técnico' and activo")
    return cur.fetchone()["n"]


def crear_colaborador(cur, d: dict, auth_user_id):
    cur.execute("insert into colaborador(id, nombre, correo, rol, auth_user_id) values (%s,%s,%s,%s,%s)",
                (d["id"].strip().lower(), d["nombre"].strip(), d["correo"].strip().lower(), d["rol"], auth_user_id))


def actualizar_colaborador(cur, id_: str, **campos):
    assert set(campos) <= {"rol", "ausente", "activo", "auth_user_id", "correo"}
    sets = ", ".join(f"{k} = %s" for k in campos)
    cur.execute(f"update colaborador set {sets} where id = %s", (*campos.values(), id_))


def cliente_existe(cur, id_: str) -> bool:
    cur.execute("select 1 from cliente where id = %s", (id_,))
    return cur.fetchone() is not None


def listar_clientes(cur):
    cur.execute("select id, nombre from cliente order by nombre")
    return cur.fetchall()


def upsert_cliente(cur, id_: str, nombre: str) -> str:
    cur.execute("select nombre from cliente where id = %s", (id_,))
    e = cur.fetchone()
    if not e:
        cur.execute("insert into cliente(id, nombre) values (%s,%s)", (id_, nombre))
        return "nuevo"
    if e["nombre"] != nombre:
        cur.execute("update cliente set nombre = %s where id = %s", (nombre, id_))
        return "actualizado"
    return "igual"


def solicitud(cur, ref: str):
    cur.execute(f"select {COL_SOL} {DESDE_SOL} where s.ref = %s", (ref,))
    return cur.fetchone()


def buscar_duplicado(cur, cliente_id: str, pedido_ref: str | None, excluir: str | None = None):
    if not cliente_id or not pedido_ref:
        return None
    cur.execute("select ref from solicitud where not anulada and cliente_id = %s and lower(pedido_ref) = lower(%s) "
                "and ref is distinct from %s limit 1", (cliente_id, pedido_ref, excluir))
    return cur.fetchone()


def insertar_solicitud(cur, d: dict, registrada_por: str) -> dict:
    cur.execute(
        "insert into solicitud(cliente_id, contacto_nombre, contacto_medio, pedido_ref, asunto, canal, estado, "
        "responsable_id, fecha_recepcion, registrada_por) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning ref",
        (d["cliente_id"], d["contacto_nombre"], d["contacto_medio"], d["pedido_ref"], d["asunto"], d["canal"],
         d["estado"], d["responsable_id"], d["fecha_recepcion"], registrada_por))
    return solicitud(cur, cur.fetchone()["ref"])


def actualizar_solicitud(cur, ref: str, version: int | None, campos: dict):
    """Control de concurrencia: si se indica la versión y ya cambió, no actualiza y avisa."""
    assert set(campos) <= EDITABLES
    sets = ", ".join(f"{k} = %s" for k in campos)
    sql, params = f"update solicitud set {sets} where ref = %s", [*campos.values(), ref]
    if version is not None:
        sql += " and version = %s"
        params.append(version)
    cur.execute(sql, params)
    if cur.rowcount == 0:
        raise ErrorNegocio("Los datos de la solicitud cambiaron mientras los editabas; vuelve a cargarla e inténtalo de nuevo.", 409,
                           {"conflicto_de_version": True})


def buscar(cur, f: dict, limite: int = 200):
    where, p = ["true"], []
    if f.get("ref"):
        where.append("s.ref ilike %s"); p.append(f"%{f['ref'].strip()}%")
    if f.get("cliente"):
        where.append("(c.nombre ilike %s or s.cliente_id ilike %s)"); p += [f"%{f['cliente'].strip()}%"] * 2
    if f.get("pedido"):
        where.append("s.pedido_ref ilike %s"); p.append(f"%{f['pedido'].strip()}%")
    if f.get("responsable_id"):
        where.append("s.responsable_id = %s"); p.append(f["responsable_id"])
    if f.get("estado") == "Anulada":
        where.append("s.anulada")
    elif f.get("estado"):
        where.append("not s.anulada and s.estado = %s"); p.append(f["estado"])
    if f.get("desde"):
        where.append("(s.fecha_recepcion at time zone 'America/Bogota')::date >= %s"); p.append(f["desde"])
    if f.get("hasta"):
        where.append("(s.fecha_recepcion at time zone 'America/Bogota')::date <= %s"); p.append(f["hasta"])
    cur.execute(f"select {COL_SOL} {DESDE_SOL} where {' and '.join(where)} order by s.fecha_registro desc, s.ref desc limit %s", (*p, limite))
    return cur.fetchall()


def contar(cur) -> dict:
    cur.execute("select count(*) as total, count(*) filter (where anulada) as anuladas from solicitud")
    return cur.fetchone()


def historia(cur, ref: str):
    cur.execute("select cm.id, cm.fecha, cm.usuario_id, u.nombre as usuario, cm.campo, cm.anterior, cm.nuevo, cm.motivo, cm.origen "
                "from cambio cm join colaborador u on u.id = cm.usuario_id where cm.solicitud_ref = %s order by cm.fecha, cm.id", (ref,))
    return cur.fetchall()


def sin_responsable_activo(cur):
    cur.execute(f"select {COL_SOL} {DESDE_SOL} where not s.anulada and r.ausente order by s.fecha_registro")
    return cur.fetchall()


def auditar(cur, usuario_id: str | None, accion: str, detalle: str = ""):
    cur.execute("insert into auditoria(usuario_id, accion, detalle) values (%s,%s,%s)", (usuario_id, accion, detalle))


def listar_auditoria(cur, limite: int = 200):
    cur.execute("select id, fecha, usuario_id, accion, detalle from auditoria order by id desc limit %s", (limite,))
    return cur.fetchall()


def listar_respaldos(cur, limite: int = 100):
    cur.execute("select id, fecha, tipo, resultado, detalle, usuario_id from respaldo_registro order by id desc limit %s", (limite,))
    return cur.fetchall()


def registrar_respaldo(cur, tipo: str, resultado: str, detalle: str, usuario_id: str):
    cur.execute("insert into respaldo_registro(tipo, resultado, detalle, usuario_id) values (%s,%s,%s,%s)",
                (tipo, resultado, detalle, usuario_id))
