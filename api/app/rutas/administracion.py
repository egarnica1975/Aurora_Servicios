from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app import identidad
from app.datos import repositorio as repo
from app.datos.conexion import transaccion
from app.dominio import reglas
from app.errores import ErrorNegocio
from app.seguridad import usuario_actual

router = APIRouter(tags=["administración"])


class NuevoUsuario(BaseModel):
    id: str | None = None
    nombre: str | None = None
    correo: str | None = None
    rol: str | None = None
    clave_inicial: str | None = None


class CambioRol(BaseModel):
    rol: str


class AsignarCuenta(BaseModel):
    correo: str
    clave_inicial: str


class ImportacionClientes(BaseModel):
    texto: str


class RegistroRespaldo(BaseModel):
    tipo: str
    resultado: str
    detalle: str = ""


@router.get("/clientes")
def clientes(u: dict = Depends(usuario_actual)):
    with transaccion(u) as cur:
        return {"clientes": repo.listar_clientes(cur)}


@router.get("/colaboradores")
def colaboradores(u: dict = Depends(usuario_actual)):
    with transaccion(u) as cur:
        lista = repo.listar_colaboradores(cur)
    if u["rol"] != "administrador técnico":   # correo y estado de la cuenta: solo para quien administra cuentas
        lista = [{k: v for k, v in c.items() if k not in ("correo", "con_cuenta")} for c in lista]
    return {"colaboradores": lista}


@router.get("/catalogos")
def catalogos(u: dict = Depends(usuario_actual)):
    with transaccion(u) as cur:
        return {"canales": sorted(repo.catalogo(cur, "canal")), "estados": sorted(repo.catalogo(cur, "estado"))}


@router.post("/clientes/importar")
def importar_clientes(d: ImportacionClientes, u: dict = Depends(usuario_actual)):
    reglas.exigir_rol(u, ("administrador técnico",), "Solo el administrador técnico importa el directorio de clientes.")
    filas = reglas.interpretar_clientes(d.texto)
    n = {"nuevo": 0, "actualizado": 0, "igual": 0}
    rechazados = []
    with transaccion(u) as cur:
        for i, f in enumerate(filas, start=1):
            id_, nombre = str(f.get("id", "")).strip(), str(f.get("nombre", "")).strip()
            if not id_ or not nombre:
                rechazados.append({"fila": i, "motivo": "Falta el id o el nombre."})
                continue
            n[repo.upsert_cliente(cur, id_, nombre)] += 1
        repo.auditar(cur, u["id"], "Importar clientes",
                     f"{n['nuevo']} nuevos, {n['actualizado']} actualizados, {len(rechazados)} rechazados")
    return {"nuevos": n["nuevo"], "actualizados": n["actualizado"], "rechazados": rechazados}


@router.post("/usuarios", status_code=201)
def crear_usuario(d: NuevoUsuario, u: dict = Depends(usuario_actual)):
    datos = d.model_dump()
    with transaccion(u) as cur:
        reglas.validar_nuevo_usuario(u, datos, bool(datos["id"]) and repo.colaborador(cur, datos["id"].strip().lower()))
    if not d.clave_inicial:
        raise ErrorNegocio("Indica una contraseña inicial para la cuenta.")
    auth_id = identidad.proveedor().crear_cuenta(d.correo.strip().lower(), d.clave_inicial)
    with transaccion(u) as cur:
        repo.crear_colaborador(cur, datos, auth_id)
        repo.auditar(cur, u["id"], "Alta de usuario", f"{d.nombre.strip()} ({d.rol})")
    return {"id": d.id.strip().lower()}


@router.post("/usuarios/{id_}/cuenta")
def asignar_cuenta(id_: str, d: AsignarCuenta, u: dict = Depends(usuario_actual)):
    """Da cuenta de ingreso a una persona que ya existe en el directorio (por ejemplo, la de la demostración)."""
    reglas.exigir_rol(u, ("administrador técnico",), "Solo el administrador técnico asigna cuentas.")
    with transaccion(u) as cur:
        c = repo.colaborador(cur, id_)
        if not c:
            raise ErrorNegocio("La cuenta no existe.", 404)
        if c["auth_user_id"]:
            raise ErrorNegocio("Esa persona ya tiene una cuenta de ingreso.", 409)
    auth_id = identidad.proveedor().crear_cuenta(d.correo.strip().lower(), d.clave_inicial)
    with transaccion(u) as cur:
        repo.actualizar_colaborador(cur, id_, auth_user_id=auth_id, correo=d.correo.strip().lower())
        repo.auditar(cur, u["id"], "Asignar cuenta", c["nombre"])
    return {"id": id_}


@router.put("/usuarios/{id_}/rol")
def cambiar_rol(id_: str, d: CambioRol, u: dict = Depends(usuario_actual)):
    with transaccion(u) as cur:
        c = repo.colaborador(cur, id_)
        reglas.validar_cambio_rol(u, c, d.rol, repo.contar_admin_activos(cur))
        repo.actualizar_colaborador(cur, id_, rol=d.rol)
        repo.auditar(cur, u["id"], "Cambio de rol", f"{c['nombre']}: {c['rol']} → {d.rol}")
    return {"id": id_, "rol": d.rol}


@router.post("/usuarios/{id_}/desactivar")
def desactivar(id_: str, u: dict = Depends(usuario_actual)):
    """Desactiva el acceso sin borrar nada: la historia de la persona se conserva."""
    with transaccion(u) as cur:
        c = repo.colaborador(cur, id_)
        reglas.validar_desactivar(u, c, repo.contar_admin_activos(cur))
        repo.actualizar_colaborador(cur, id_, activo=False)
        repo.auditar(cur, u["id"], "Desactivar cuenta", c["nombre"])
    if c["auth_user_id"]:
        identidad.proveedor().desactivar_cuenta(str(c["auth_user_id"]))
    return {"id": id_, "activo": False}


@router.get("/auditoria")
def auditoria(u: dict = Depends(usuario_actual)):
    reglas.exigir_rol(u, ("administrador técnico",), "Solo el administrador técnico consulta la auditoría.")
    with transaccion(u) as cur:
        return {"auditoria": repo.listar_auditoria(cur)}


@router.get("/respaldos")
def respaldos(u: dict = Depends(usuario_actual)):
    reglas.exigir_rol(u, ("administrador técnico",), "Solo el administrador técnico consulta los respaldos.")
    with transaccion(u) as cur:
        return {"respaldos": repo.listar_respaldos(cur)}


@router.post("/respaldos", status_code=201)
def registrar_respaldo(d: RegistroRespaldo, u: dict = Depends(usuario_actual)):
    reglas.exigir_rol(u, ("administrador técnico",), "Solo el administrador técnico registra respaldos.")
    if d.tipo not in ("volcado", "restauración") or d.resultado not in ("exitoso", "fallido"):
        raise ErrorNegocio("Tipo (volcado o restauración) y resultado (exitoso o fallido) no válidos.")
    with transaccion(u) as cur:
        repo.registrar_respaldo(cur, d.tipo, d.resultado, d.detalle, u["id"])
    return {"registrado": True}
