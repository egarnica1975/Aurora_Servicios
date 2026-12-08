## 1. Base de la API
- [x] 1.1 Estructura `api/` con capas rutas, dominio y datos, configuración por ambiente y conexión a PostgreSQL.
- [x] 1.2 Prueba de concepto de ingreso mediado: Supabase Auth, registro del intento y validación del JWT (D3).
- [x] 1.3 Prueba de concepto de la segunda capa de autorización (D4) y decisión registrada en `docs/plan-v2.md`.

## 2. Reglas y operaciones (`api-solicitudes`)
- [x] 2.1 Funciones de dominio: validación, referencia, cambio de estado, reasignación, anulación, duplicados.
- [x] 2.2 Rutas de solicitudes, clientes y consulta de historia.
- [x] 2.3 Mensajes de error claros en español.
- [x] 2.4 Control de versión para cambios concurrentes.
- [x] 2.5 Verificar los escenarios de api-solicitudes.

## 3. Cuentas y roles (`autenticacion`)
- [x] 3.1 Ingreso, cierre de sesión y expiración.
- [x] 3.2 Roles aplicados en cada ruta y restricción del administrador técnico.
- [x] 3.3 Auditoría de ingreso y de fallo.
- [x] 3.4 Alta, asignación y desactivación de usuarios.
- [x] 3.5 Verificar los escenarios de autenticación.

## 4. Pruebas de contrato
- [x] 4.1 Una prueba por escenario de H1 cubierto, contra PostgreSQL local con datos ficticios.
- [ ] 4.2 Integrar las pruebas en la integración continua (ver `v2-despliegue`).
- [x] 4.3 Verificar los escenarios de pruebas de contrato.
