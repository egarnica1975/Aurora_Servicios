# Costos de la V2 (TCO de referencia)

Consulta: 25-nov-2026. Precios en USD de las páginas oficiales; conversión con la TRM de 3.309,55 COP/USD (18-nov-2026, Portafolio), que cambia a diario. Límite del caso (E10): operación hasta COP 300.000 al mes ≈ USD 90,6 a esa TRM; inversión hasta COP 12.000.000.

Estado: **referencia, no presupuesto.** Faltan: dominio, correo de avisos, horas del proveedor (no hay datos en el caso) y uso real.

**Decisión del 25-nov-2026:** proyecto académico no comercial; se usan Supabase Free y Vercel Hobby (USD 0/mes). Lo que sigue es la referencia si el proyecto pasara a ser comercial.

## Consulta del 8-dic-2026 (tareas 1.1 y 4.1 de v2-despliegue)

Fuentes oficiales consultadas el 8-dic-2026: supabase.com/pricing y su ayuda sobre costo de un proyecto solo de base de datos; vercel.com/docs/plans/hobby, vercel.com/pricing y vercel.com/docs/deployments/rollback-production-deployment.

| Servicio | Plan elegido | USD/mes | Qué se confirmó el 8-dic | Límite que afecta a Aurora |
|---|---|---|---|---|
| Supabase | Free | 0 | Base de 500 MB sobre CPU compartida y 500 MB de RAM; hasta 2 proyectos activos; **se pausa tras una semana de baja actividad**; sin respaldos ni recuperación a un punto en el tiempo; Supabase recomienda exportar los datos con su CLI. | Pausa semanal y respaldo solo manual (decisión del 25-nov). Con un solo proyecto no hay ambiente de capacitación. |
| Vercel | Hobby | 0 | Gratuito y limitado a uso personal no comercial; FastAPI corre como una sola función con Fluid compute; el paquete tiene un tope de 500 MB. | Es un proyecto académico no comercial. **Si se usara comercialmente hay que pasar a Pro.** En Hobby solo se puede volver a la versión de producción inmediatamente anterior. |
| GitHub Actions | Cuenta existente | 0 | No se consultó el cupo de minutos. | Minutos incluidos `[por definir]`: se mide con las primeras ejecuciones. |

**Total mensual previsto: USD 0 (COP 0)**, frente al límite de COP 300.000 al mes (E10): dentro del límite. La inversión inicial es 0 en licencias; las horas de quien configura no se valoran (el caso no las documenta).

No se reconfirmaron el 8-dic los precios de Vercel Pro (USD 20 por usuario, consultado el 25-nov) ni el de Supabase Pro (USD 25, visto en la página de precios el 8-dic); siguen siendo la referencia si el proyecto fuera comercial. La TRM de la tabla de arriba es del 18-nov-2026 y no se actualizó.

Costos que no cubre esta tabla: dominio propio, correo de avisos y horas del proveedor (`[por definir]`).

## Supuestos de la tabla de referencia comercial
- Un solo proyecto de Supabase (ambiente de trabajo); la capacitación sigue en la V1.
- API en Python/FastAPI y front estático en Vercel.
- Consumo dentro de lo incluido; no se estimó uso real.

## Componentes

| Componente | Plan | USD/mes | COP/mes aprox. | Fuente y notas |
|---|---|---|---|---|
| Supabase | Pro (por organización) | 25 | 82.700 | supabase.com/pricing. Incluye $10 de crédito de cómputo (una instancia Micro), 8 GB de disco, respaldos diarios con 7 días de retención. |
| Supabase | Free | 0 | 0 | 500 MB; los proyectos se pausan tras una semana sin actividad; sin respaldos automáticos según la documentación de respaldos. No apto para producción. |
| Vercel | Pro (1 usuario) | 20 | 66.200 | vercel.com/pricing. Incluye $20 de crédito de uso; cobra uso adicional (CPU activa, invocaciones). |
| Vercel | Hobby | 0 | 0 | Para uso personal no comercial según Vercel; no recomendado para la operación de Aurora. |
| GitHub Actions | repositorio ya existente | 0 | 0 | Para pruebas y respaldo lógico; revisar minutos incluidos. |

## Escenarios

| Escenario | USD/mes | COP/mes aprox. | Frente a COP 300.000 |
|---|---|---|---|
| E1. Supabase Pro + Vercel Pro | 45 | 148.900 | Dentro (≈50 %) |
| E2. Supabase Pro + Vercel Hobby | 25 | 82.700 | Dentro, pero Hobby no es comercial |
| E3. E1 + PITR de 7 días (USD 100/mes por proyecto) | 145 | 479.900 | **Excede** |

## Respaldo (decisión: solo volcado manual)

| Opción | Costo adicional | Pérdida máxima de datos | Estado |
|---|---|---|---|
| Volcado manual de la base (`pg_dump` o `supabase db dump`) | USD 0 | Todo lo posterior al último volcado | **Elegida** |
| Respaldo diario nativo (Supabase Pro, 7 días) | Incluido en USD 25 | Hasta 24 h | Descartada: no comercial |
| Copia lógica programada con GitHub Actions | USD 0 a muy bajo | Hasta 24 h | Descartada por decisión del usuario (sin respaldo programado) |
| PITR 7 días | USD 100 | Minutos | Descartada |

## Pendiente
Si el proyecto se hiciera comercial, completar dominio, correo y horas del proveedor, y recalcular con la TRM del día.
