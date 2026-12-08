# Verificación de escenarios · V2 (8-dic-2026)

Cada escenario de los cambios `v2-front-conectado` y `v2-api-backend` y de los escenarios de H1 cubiertos por la V2 tiene al menos una prueba automática. Se ejecutan con `pytest` (contra PostgreSQL local, datos ficticios; las del navegador usan Playwright y Chromium). Lo que la V2 no cubre se dice abajo y no se presenta como cumplido.

Cómo ejecutarlas: `cd api && pytest -q` (ver `docs/probar-api-local.md`).

## interfaz-web (`v2-front-conectado`)

| Escenario | Prueba |
|---|---|
| Registrar desde la interfaz | `test_front::test_registrar_muestra_la_referencia_y_queda_en_la_bandeja` |
| Datos desde la API | `test_front::test_bandeja_lista_detalle_e_historia` |
| Operación rechazada por el servidor | `test_front::test_sin_cambios_el_servidor_lo_dice`, `test_rechazo_del_servidor_conserva_el_borrador` |
| Ingreso exitoso | `test_front::test_ingreso_exitoso`, `test_cada_rol_ve_sus_pestanas` |
| Credenciales incorrectas | `test_front::test_credenciales_incorrectas` |
| Cierre y reapertura | `test_front::test_registrar_muestra_la_referencia_y_queda_en_la_bandeja` (recarga y vuelve a ingresar), `test_cerrar_sesion_y_recargar` |
| Falla de red al guardar | `test_front::test_falla_de_red_no_pierde_el_borrador` |
| Importar un CSV con una fila inválida | `test_front::test_admin_importa_clientes_con_reporte` |

Corrección de especificación (8-dic, confirmada por el usuario): la importación de clientes es del **administrador técnico**, como en la V1 y en la API; la especificación decía «coordinador».

## api-solicitudes (`v2-api-backend`)

| Escenario | Prueba |
|---|---|
| Registro por la API | `test_api::test_registrar_asigna_referencia_e_historia` |
| Operación sin permiso | `test_api::test_anular`, `test_reasignar_solo_coordinador_con_motivo` |
| Petición que omite la interfaz | `test_contrato_h1::test_peticion_que_omite_la_interfaz_sin_cliente_no_guarda_nada` |
| Reasignar sin motivo | `test_api::test_reasignar_solo_coordinador_con_motivo`, `test_contrato_h1::test_asignacion_reasignacion_sin_motivo` |
| Campo obligatorio ausente | `test_api::test_registrar_campos_obligatorios` |
| Error interno | `test_api::test_error_interno_mensaje_general_y_detalle_solo_en_el_registro` |
| Registros simultáneos | `test_api::test_registros_simultaneos_referencias_distintas` |
| Edición simultánea | `test_api::test_conflicto_de_version`, `test_front::test_conflicto_de_version_recarga_la_solicitud` |
| Posible duplicado | `test_api::test_duplicado_cliente_pedido` |
| Ejecución de las pruebas | `test_contrato_h1.py` (tabla siguiente) |

## autenticacion (`v2-api-backend`)

| Escenario | Prueba |
|---|---|
| Ingreso con credenciales | `test_api::test_ingreso_correcto_y_yo` |
| Sin autenticación | `test_api::test_sin_token_o_token_invalido` |
| Asesor sin permiso de anular | `test_api::test_anular` |
| Administrador técnico y contenido | `test_api::test_admin_tecnico_no_ve_contenido`, `test_segunda_capa_la_base_oculta_el_contenido_al_administrador_tecnico` |
| Ingreso fallido | `test_api::test_ingreso_fallido_queda_en_auditoria` |
| Ingreso exitoso | `test_api::test_ingreso_correcto_y_yo` (cuenta el evento en auditoría) |
| Desactivar a un colaborador | `test_api::test_desactivar_conserva_historia`, `test_cuenta_desactivada_sin_acceso` |
| Asignar cuenta a colaborador migrado | `test_api::test_asignar_cuenta_a_persona_existente` |
| Sesión expirada | `test_api::test_token_expirado`, `test_front::test_sesion_vencida_vuelve_al_ingreso` |

## Escenarios de H1 (pruebas de contrato: `api/tests/test_contrato_h1.py`)

Una prueba por escenario, con el nombre `test_<capacidad>_<escenario>`.

| Capacidad | Escenarios cubiertos |
|---|---|
| acceso-datos (9) | Alta de usuario · Ingreso sin cuenta propia · Agente registra y edita lo propio · Coordinador reasigna · Consulta no modifica · El proveedor no ve datos de clientes · Campos permitidos · Inicio de sesión fallido · Cambio de rol |
| asignacion (7) | Solicitud sin responsable · Un solo responsable · Reasignación registrada · Reasignación sin motivo · Agente ausente · Reasignación por lote · Agente intenta reasignar una ajena |
| historial (5) | Cambio de estado · Cambio sin registro manual · Intento de modificar la historia · Anulación con motivo · Reconstruir lo ocurrido |
| solicitudes (12) | Referencia generada · La referencia no cambia · Dos solicitudes nunca comparten referencia · Registro completo en un paso · Registro posterior al contacto · Falta un campo obligatorio · Valor fuera de la lista · Catálogo de estados inicial · Solicitud sin pedido · Varias del mismo pedido · Evitar que el cliente repita su historia · Aviso de posible duplicado |

## Escenarios de H1 que la V2 no da por cumplidos

| Escenario | Estado | Por qué |
|---|---|---|
| Separación de ambientes (acceso-datos) | **No cubierto** | Decisión D-06: un solo ambiente y sin capacitación en la V2; la capacitación sigue en la V1. |
| Respaldo exitoso / Respaldo fallido (respaldo) | **No cubierto** | No hay respaldo programado (alcance académico, USD 0). El volcado es manual y se deja constancia en la pantalla «Respaldo y datos»; el aviso de fallo sigue `[canal por definir]`. |
| Prueba de restauración (respaldo) | **Aplazado** | La prueba real de respaldo y restauración la aplazó el usuario; el procedimiento está en `docs/procedimiento-respaldo.md`. |
| Procedimiento disponible (respaldo) | **Parcial** | Existe el procedimiento escrito; falta el último resultado de una prueba de restauración real. |

Consecuencia: H1 **no se archiva** todavía. Las pruebas pasan, pero estos escenarios no están cubiertos y el cierre de H1 exige decidir cómo se registran.
