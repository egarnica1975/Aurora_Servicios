# Probar la API local contra Supabase (etapa 0 del front)

Datos de la persona (identificador, nombre, correo) se escriben **solo** en el SQL Editor de Supabase; no van en el repositorio.

## 1. Crear la fila de la persona administradora
En Supabase › SQL Editor, con la cuenta ya creada en Authentication › Users:

```sql
insert into colaborador (id, nombre, rol, correo, auth_user_id)
values ('<identificador>', '<Nombre>', 'administrador técnico', '<correo>',
        (select id from auth.users where email = '<correo>'));
select id, nombre, rol, correo, auth_user_id is not null as con_cuenta from colaborador where id = '<identificador>';
```

Debe devolver una fila con `con_cuenta = true`. Si es `false`, el correo no coincide con el de Authentication › Users.

## 2. Preparar el entorno (en tu computador)
```
git pull
cd api
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # y completa los valores (ver comentarios del archivo)
```

## 3. Arrancar
```
uvicorn app.main:app --reload --env-file .env
```
- `http://127.0.0.1:8000/salud` debe responder `{"estado":"ok"}`.
- `http://127.0.0.1:8000/docs` es la documentación interactiva: prueba `POST /auth/ingreso`, copia el `token` y úsalo en «Authorize» para llamar a `GET /yo`.

## Si algo falla
| Síntoma | Causa probable |
|---|---|
| `salud` no responde | La API no arrancó: revisa el mensaje de uvicorn |
| 500 al ingresar | `DATABASE_URL` o claves mal copiadas; revisa la consola de uvicorn |
| «Correo o contraseña incorrectos» | Credenciales de Supabase Auth |
| «Tu cuenta no tiene acceso» | No existe la fila en `colaborador` (paso 1) o `activo = false` |
| `/yo` responde 401 con token válido | Validación del token: ver `SUPABASE_JWT_SECRET` / `SUPABASE_URL` |

## 4. Ver el front
Con la API en marcha, abre `http://127.0.0.1:8000/`: la propia API entrega la carpeta `web/` (D-15). En la etapa 1 todavía usa los datos de práctica de la V1 en el navegador; se conecta a la API en las etapas 2 a 6.
