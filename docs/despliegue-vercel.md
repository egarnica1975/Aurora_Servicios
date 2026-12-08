# Despliegue en Vercel (v2-despliegue)

Proyecto académico no comercial: Vercel Hobby y Supabase Free, un solo ambiente, USD 0 (ver `docs/costos-v2.md`). Todo lo que sigue usa datos ficticios.

## Qué se despliega
Una sola función de Python (la API FastAPI) que también entrega el front de `web/` en el mismo dominio (D-15).

| Archivo (raíz del repositorio) | Para qué |
|---|---|
| `index.py` | Punto de entrada: agrega `api/` a la ruta de Python y expone `app`. |
| `requirements.txt` | Dependencias de ejecución (las que instala Vercel). `api/requirements.txt` la incluye más `pytest`. |
| `.python-version` | Python 3.13 (Vercel admite 3.12, 3.13 y 3.14). |
| `vercel.json` | Duración máxima y archivos que no viajan en la función (pruebas, especificaciones, V1). |
| `.vercelignore` | Lo que no se sube (anclado a la raíz: `/app` es la V1; `api/app` sí viaja). |

## Variables de entorno (Vercel › Project › Settings › Environment Variables)
Se escriben **solo** ahí y en tu `api/.env` local; nunca en el repositorio. Márcalas como *Sensitive* las secretas.

| Variable | Valor | ¿Secreta? |
|---|---|---|
| `DATABASE_URL` | Supabase › **Connect** › **Transaction pooler** (puerto 6543), con la contraseña de la base | Sí |
| `SUPABASE_URL` | `https://<ref-del-proyecto>.supabase.co` | No |
| `SUPABASE_ANON_KEY` | Clave pública (publishable / anon) | No |
| `SUPABASE_SERVICE_ROLE_KEY` | Clave secreta (secret / service_role) | Sí |
| `SUPABASE_JWT_SECRET` | Vacía si el proyecto usa claves de firma nuevas (tu caso usa ES256) | Sí |
| `FORZAR_HTTPS` | `1` | No |

Por qué el pooler de transacciones: cada petición a la API abre y cierra su conexión; el pooler evita agotar las conexiones de la base. La API ya es compatible (transacciones cortas, `set local`, sin sentencias preparadas). La conexión exige TLS automáticamente cuando el servidor no es local.

## Fase A · Prueba de concepto (tareas 1.2, 1.3, 2.1, 2.3, 4.2)

1. **Supabase:** copia la cadena del *Transaction pooler* y anota la **región** del proyecto (Settings › General). La región de la función de Vercel conviene que sea cercana; hoy `[por definir]`.
2. **Vercel:** entra con tu cuenta de GitHub (plan Hobby) › *Add New… › Project* › importa `Aurora_Servicios`. No cambies el *Root Directory* (la raíz). El preset debe aparecer como **FastAPI**. Agrega las variables de la tabla y pulsa *Deploy*.
3. **Comprueba** (reemplaza `<dominio>` por el que te dé Vercel; en Windows `curl` ya viene instalado):
   - Abre `https://<dominio>/`: debe verse el ingreso y poder entrar con `user_garni`.
   - `curl https://<dominio>/salud` → `{"estado":"ok"}`.
   - `curl https://<dominio>/salud/bd` → `{"estado":"ok","bd":"ok","ms":…}`. Si responde 503, la conexión a la base falla (revisa `DATABASE_URL`).
   - `curl -i http://<dominio>/salud` → debe terminar en HTTPS (redirección 301, 307 o 308).
4. **Arranque en frío:** espera unos 15 minutos sin usar la aplicación y ejecuta, en una sola línea, cinco veces seguidas:
   `curl -s -o NUL -w "%{time_total}\n" https://<dominio>/salud/bd`
   La primera es el arranque en frío; las demás, el funcionamiento normal. Anota los cinco tiempos.
5. **Registros:** Vercel › Project › *Logs*. Busca líneas que empiecen por `peticion metodo=… ruta=… estado=… ms=…`. Provoca un error de prueba (`/solicitudes` sin ingresar da 401) y confirma que aparece sin datos de personas. Anota cuánto tiempo conserva Vercel los registros en el plan Hobby (`[por definir]` hasta verlo).
6. Cuéntame los resultados (o el error del paso 2 con el registro de construcción) y registro la decisión en `docs/plan-v2.md` (D-18).

Si la construcción falla por la carpeta `api/` o por no detectar el punto de entrada, hay dos alternativas ya pensadas: declarar `[tool.vercel] entrypoint = "index:app"` en un `pyproject.toml` en la raíz, o renombrar `api/` (Vercel interpreta esa carpeta como funciones). Si el costo en conexiones o el arranque en frío no sirven, se reabre la decisión y se usa un servidor siempre encendido.

## Fase B · Despliegue controlado por la integración continua (tareas 2.2, 3.1)

La integración continua (`.github/workflows/ci.yml`) ejecuta en cada cambio: validación de OpenSpec, las pruebas (API, contrato de H1 y navegador) con PostgreSQL, y el escaneo de secretos (gitleaks y la prueba `test_el_repositorio_no_contiene_secretos`). El despliegue a producción solo ocurre si todo pasa y el cambio está en `main`.

Para activarlo, después de la fase A:
1. Vercel › *Account Settings › Tokens*: crea un token (guárdalo en un lugar seguro).
2. GitHub › repositorio › *Settings › Secrets and variables › Actions*:
   - Secrets: `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` (los dos últimos están en Vercel › Project › Settings › General, y en `.vercel/project.json` si usas la CLI).
   - Variables: `URL_PRODUCCION` (`https://<dominio>`) y `DESPLIEGUE_CI` = `true`.
3. Avísame y agrego `"git": { "deploymentEnabled": false }` a `vercel.json` para que Vercel deje de desplegar por su cuenta; así una prueba fallida bloquea de verdad el despliegue.

## Reversión (tarea 3.2)

La reversión no reconstruye nada: Vercel apunta el tráfico de producción a la versión anterior en segundos.

- **Panel:** Vercel › Project › *Deployments* o la ficha de producción › **Instant Rollback**.
- **CLI:** `vercel rollback` (vuelve a la versión de producción inmediatamente anterior). Estado: `vercel rollback status`. Para deshacer la reversión: `vercel promote <url-o-id>`.
- **Límite del plan Hobby:** solo se puede volver a la versión **inmediatamente anterior**; volver a una más antigua exige Pro.
- Tras una reversión Vercel deja de asignar automáticamente el dominio de producción a los despliegues nuevos hasta que se promueva uno.
- **Base de datos:** las migraciones de `supabase/migrations/` son hacia adelante. Antes de aplicar una migración, confirma que la versión anterior de la API sigue funcionando con ella; si no, la reversión de la API deja de ser segura y la migración debe documentarse como irreversible.
- Procedimiento de prueba (a ejecutar en la fase A): despliega un cambio trivial, ejecuta `vercel rollback`, comprueba con `/salud/bd` que responde y anota el tiempo.

## Observabilidad mínima (tarea 4.2)
- Cada petición deja una línea `peticion metodo= ruta= estado= ms=` con la ruta como plantilla (por ejemplo `/solicitudes/{ref}`); nunca cuerpo, consulta ni identidad de la persona.
- Los errores del servidor (estado 500 o más) quedan como aviso, y el detalle técnico del fallo queda solo en el registro del servidor. Ese detalle es el mensaje de la base o del código: puede mencionar nombres de tablas o columnas, pero no se registran los datos de las solicitudes. Si un fallo de la base citara un valor, ese valor sería un identificador técnico; se revisa en la fase A.
- Disponibilidad: `/salud` (la API responde) y `/salud/bd` (llega a la base). Ninguna entrega datos.
- Herramienta de observabilidad externa y retención: `[por definir]`; se usan los registros de Vercel (*Logs*).
