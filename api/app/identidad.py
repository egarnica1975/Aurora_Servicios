"""Proveedor de identidad (Supabase Auth). Interfaz pequeña para poder sustituirla en las pruebas.
NOTA: SupabaseAuth se escribió según la documentación de Supabase Auth y NO se ha probado contra un proyecto real."""
import os
from typing import Protocol

import httpx

from app.errores import ErrorNegocio


class ProveedorIdentidad(Protocol):
    def iniciar_sesion(self, correo: str, clave: str) -> tuple[str, str]:
        """Devuelve (auth_user_id, token_de_acceso) o lanza ErrorNegocio si las credenciales no valen."""

    def crear_cuenta(self, correo: str, clave: str) -> str:
        """Crea la cuenta y devuelve su auth_user_id."""

    def desactivar_cuenta(self, auth_user_id: str) -> None: ...


class SupabaseAuth:
    def __init__(self):
        self.url = os.environ["SUPABASE_URL"].rstrip("/")
        self.clave_publica = os.environ["SUPABASE_ANON_KEY"]
        self.clave_servicio = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

    def iniciar_sesion(self, correo, clave):
        r = httpx.post(f"{self.url}/auth/v1/token", params={"grant_type": "password"},
                       headers={"apikey": self.clave_publica}, json={"email": correo, "password": clave}, timeout=15)
        if r.status_code != 200:
            raise ErrorNegocio("Correo o contraseña incorrectos.", 401)
        d = r.json()
        return d["user"]["id"], d["access_token"]

    def _admin(self):
        if not self.clave_servicio:
            raise ErrorNegocio("Falta configurar la clave de servicio para administrar cuentas.", 500)
        return {"apikey": self.clave_servicio, "Authorization": f"Bearer {self.clave_servicio}"}

    def crear_cuenta(self, correo, clave):
        r = httpx.post(f"{self.url}/auth/v1/admin/users", headers=self._admin(), timeout=15,
                       json={"email": correo, "password": clave, "email_confirm": True})
        if r.status_code not in (200, 201):
            raise ErrorNegocio("No se pudo crear la cuenta de ingreso (¿el correo ya existe o la clave es débil?).", 400)
        return r.json()["id"]

    def desactivar_cuenta(self, auth_user_id):
        httpx.put(f"{self.url}/auth/v1/admin/users/{auth_user_id}", headers=self._admin(), timeout=15,
                  json={"ban_duration": "876000h"})


_proveedor: ProveedorIdentidad | None = None


def proveedor() -> ProveedorIdentidad:
    global _proveedor
    if _proveedor is None:
        _proveedor = SupabaseAuth()
    return _proveedor
