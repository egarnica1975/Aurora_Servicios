"""Reglas de negocio de H1. Funciones puras: no conocen HTTP ni la base de datos (regla 5 del proyecto).
Reproducen el comportamiento del módulo Negocio de la V1 (app/index.html)."""
import csv
import io
import json
from datetime import datetime

from app.errores import ErrorNegocio

ROLES = ["agente", "coordinador", "consulta", "administrador técnico"]
PUEDEN_SER_RESPONSABLE = ("agente", "coordinador")
MOTIVO_ASUME = "Asume por ausencia del responsable"


def _vacio(x) -> bool:
    return x is None or not str(x).strip()


def puede_ser_responsable(c: dict | None) -> bool:
    return bool(c) and c["rol"] in PUEDEN_SER_RESPONSABLE and c.get("activo", True)


def exigir_rol(usuario: dict, roles: tuple, mensaje: str):
    if usuario["rol"] not in roles:
        raise ErrorNegocio(mensaje, 403)


def validar_registro(usuario, d, canales, cliente_existe, responsable, duplicado, ignorar_duplicado=False) -> dict:
    exigir_rol(usuario, ("agente", "coordinador"), "Tu rol no permite registrar solicitudes.")
    faltan = []
    if _vacio(d.get("cliente_id")):
        faltan.append("cliente")
    if _vacio(d.get("asunto")):
        faltan.append("asunto")
    if _vacio(d.get("canal")):
        faltan.append("canal")
    if d.get("fecha_recepcion") is None:
        faltan.append("fecha de recepción")
    if _vacio(d.get("responsable_id")):
        faltan.append("responsable")
    if faltan:
        raise ErrorNegocio("Falta el campo obligatorio: " + ", ".join(faltan) + ".")
    if d["canal"] not in canales:
        raise ErrorNegocio("Canal no válido. Opciones: " + ", ".join(sorted(canales)) + ".")
    if not cliente_existe:
        raise ErrorNegocio("El cliente no existe en el directorio.")
    if not puede_ser_responsable(responsable):
        raise ErrorNegocio("El responsable debe ser un agente o el coordinador.")
    if responsable["ausente"]:
        raise ErrorNegocio("El responsable está marcado como ausente.")
    if usuario["rol"] == "agente" and d["responsable_id"] != usuario["id"]:
        raise ErrorNegocio("Un agente solo puede registrar solicitudes de las que es responsable.", 403)
    cn = (d.get("contacto_nombre") or "").strip()
    cm = (d.get("contacto_medio") or "").strip()
    if bool(cn) != bool(cm):
        raise ErrorNegocio("El contacto lleva solo nombre y un medio (teléfono o correo); completa ambos o ninguno.")
    pedido = (d.get("pedido_ref") or "").strip()
    if duplicado and not ignorar_duplicado:
        raise ErrorNegocio(
            f"Posible duplicado: el cliente ya tiene la solicitud {duplicado['ref']} abierta para ese pedido.",
            409, {"duplicado": duplicado["ref"], "requiere_confirmacion": True})
    return {
        "cliente_id": d["cliente_id"], "asunto": d["asunto"].strip(), "canal": d["canal"],
        "fecha_recepcion": d["fecha_recepcion"], "responsable_id": d["responsable_id"],
        "contacto_nombre": cn or None, "contacto_medio": cm or None, "pedido_ref": pedido or None,
        "estado": "Abierta",
    }


def puede_editar(usuario, s) -> bool:
    if not s or s["anulada"]:
        return False
    return usuario["rol"] == "coordinador" or (usuario["rol"] == "agente" and s["responsable_id"] == usuario["id"])


def calcular_edicion(usuario, s, c, canales, estados, cliente_existe_fn) -> dict:
    """Devuelve solo los campos que cambian. c: cambios pedidos (None = no tocar)."""
    if s["anulada"]:
        raise ErrorNegocio("La solicitud está anulada y no admite cambios.", 409)
    if not puede_editar(usuario, s):
        raise ErrorNegocio("Tu rol no permite editar esta solicitud.", 403)
    nuevo = {}
    if c.get("cliente_id") is not None and c["cliente_id"] != s["cliente_id"]:
        if not cliente_existe_fn(c["cliente_id"]):
            raise ErrorNegocio("El cliente no existe en el directorio.")
        nuevo["cliente_id"] = c["cliente_id"]
    if c.get("asunto") is not None and c["asunto"].strip() != s["asunto"]:
        if not c["asunto"].strip():
            raise ErrorNegocio("Falta el campo obligatorio: asunto.")
        nuevo["asunto"] = c["asunto"].strip()
    if c.get("canal") is not None and c["canal"] != s["canal"]:
        if c["canal"] not in canales:
            raise ErrorNegocio("Canal no válido. Opciones: " + ", ".join(sorted(canales)) + ".")
        nuevo["canal"] = c["canal"]
    if c.get("estado") is not None and c["estado"] != s["estado"]:
        if c["estado"] not in estados:
            raise ErrorNegocio("Estado no válido. Opciones: " + ", ".join(sorted(estados)) + ".")
        nuevo["estado"] = c["estado"]
    if c.get("pedido_ref") is not None and (c["pedido_ref"].strip() or None) != s["pedido_ref"]:
        nuevo["pedido_ref"] = c["pedido_ref"].strip() or None
    if not nuevo:
        raise ErrorNegocio("No hay cambios para guardar.")
    return nuevo


def validar_reasignacion(usuario, s, nuevo, motivo, es_asuncion=False):
    m = (motivo or "").strip()
    if not m:
        raise ErrorNegocio("La reasignación exige un motivo.")
    if s["anulada"]:
        raise ErrorNegocio(f"{s['ref']}: está anulada y no se puede reasignar.", 409)
    if not puede_ser_responsable(nuevo):
        raise ErrorNegocio("El nuevo responsable debe ser un agente o el coordinador.")
    if nuevo["ausente"]:
        raise ErrorNegocio("El nuevo responsable está marcado como ausente.")
    if nuevo["id"] == s["responsable_id"]:
        raise ErrorNegocio(f"{s['ref']}: ya tiene a ese responsable.")
    return m


def validar_reasignar(usuario, s, nuevo, motivo):
    exigir_rol(usuario, ("coordinador",), "Solo el coordinador reasigna solicitudes de otro agente; solicítaselo.")
    return validar_reasignacion(usuario, s, nuevo, motivo)


def validar_asumir(usuario, s, responsable_actual):
    exigir_rol(usuario, ("agente", "coordinador"), "Tu rol no permite asumir solicitudes.")
    if not responsable_actual or not responsable_actual["ausente"]:
        raise ErrorNegocio("Solo se pueden asumir solicitudes sin responsable activo; "
                           "si el responsable está activo, debe reasignarla el coordinador.", 403)
    return validar_reasignacion(usuario, s, usuario, MOTIVO_ASUME, True)


def validar_lote(usuario, refs, motivo):
    exigir_rol(usuario, ("coordinador",), "Solo el coordinador reasigna por lote.")
    if _vacio(motivo):
        raise ErrorNegocio("La reasignación exige un motivo.")
    if not refs:
        raise ErrorNegocio("Selecciona al menos una solicitud.")


def validar_anulacion(usuario, s, motivo) -> str:
    exigir_rol(usuario, ("coordinador",), "Solo el coordinador anula solicitudes.")
    if s["anulada"]:
        raise ErrorNegocio("La solicitud ya está anulada.", 409)
    if _vacio(motivo):
        raise ErrorNegocio("La anulación exige un motivo.")
    return motivo.strip()


def validar_ausencia(usuario, c):
    exigir_rol(usuario, ("coordinador",), "Solo el coordinador marca ausencias.")
    if not puede_ser_responsable(c):
        raise ErrorNegocio("Solo se marca ausencia de agentes o del coordinador.")


def validar_nuevo_usuario(usuario, d, existe_id):
    exigir_rol(usuario, ("administrador técnico",), "Solo el administrador técnico crea cuentas.")
    if _vacio(d.get("nombre")):
        raise ErrorNegocio("Indica el nombre de una persona.")
    if _vacio(d.get("id")):
        raise ErrorNegocio("Indica un identificador único de acceso.")
    if _vacio(d.get("correo")):
        raise ErrorNegocio("Indica el correo de la persona: es su identidad de ingreso.")
    if d.get("rol") not in ROLES:
        raise ErrorNegocio("Rol no válido.")
    if existe_id:
        raise ErrorNegocio("Ese identificador ya está en uso; cada persona tiene su cuenta.", 409)


def validar_cambio_rol(usuario, c, rol, cuantos_admin_activos):
    exigir_rol(usuario, ("administrador técnico",), "Solo el administrador técnico cambia roles.")
    if not c:
        raise ErrorNegocio("La cuenta no existe.", 404)
    if rol not in ROLES:
        raise ErrorNegocio("Rol no válido.")
    if c["rol"] == rol:
        raise ErrorNegocio("Esa cuenta ya tiene ese rol.")
    if c["rol"] == "administrador técnico" and cuantos_admin_activos < 2:
        raise ErrorNegocio("Debe quedar al menos un administrador técnico.", 409)


def validar_desactivar(usuario, c, cuantos_admin_activos):
    exigir_rol(usuario, ("administrador técnico",), "Solo el administrador técnico desactiva cuentas.")
    if not c:
        raise ErrorNegocio("La cuenta no existe.", 404)
    if not c["activo"]:
        raise ErrorNegocio("La cuenta ya está desactivada.")
    if c["rol"] == "administrador técnico" and cuantos_admin_activos < 2:
        raise ErrorNegocio("Debe quedar al menos un administrador técnico.", 409)


def interpretar_clientes(texto: str) -> list[dict]:
    """Lee una lista de clientes desde JSON (lista o clave «clientes») o CSV (separador , o ;)."""
    t = (texto or "").lstrip("﻿").strip()
    if not t:
        raise ErrorNegocio("El archivo está vacío.")
    if t[0] in "[{":
        try:
            j = json.loads(t)
        except ValueError:
            raise ErrorNegocio("El archivo no es un JSON válido.")
        filas = j if isinstance(j, list) else j.get("clientes")
        if not isinstance(filas, list):
            raise ErrorNegocio("El JSON debe ser una lista de clientes o tener la clave «clientes».")
        return filas
    primera = t.splitlines()[0]
    sep = ";" if primera.count(";") > primera.count(",") else ","
    lector = csv.DictReader(io.StringIO(t), delimiter=sep)
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in f.items()} for f in lector]
