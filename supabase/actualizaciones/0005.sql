-- Actualización: migración 0005_api.sql (generado por construir_sql.py)
-- 0005 · Apoyo a la API (v2-api-backend)
-- Versión de la solicitud para detectar ediciones simultáneas (D5), correo de ingreso,
-- y segunda capa de autorización: el administrador técnico no ve el contenido de las solicitudes (D4).

alter table solicitud add column version int not null default 1;
alter table colaborador add column correo text unique;

create function solicitud_incrementar_version() returns trigger language plpgsql as
  $$ begin new.version := old.version + 1; return new; end $$;
create trigger solicitud_version_bu before update on solicitud
  for each row execute function solicitud_incrementar_version();

grant update (correo) on colaborador to aurora_app;

-- La API fija app.rol en cada transacción; con rol «administrador técnico» las filas de solicitud y cambio no son visibles.
drop policy aurora_app_todo on solicitud;
drop policy aurora_app_todo on cambio;
create policy aurora_app_contenido on solicitud for all to aurora_app
  using (coalesce(current_setting('app.rol', true), '') <> 'administrador técnico')
  with check (coalesce(current_setting('app.rol', true), '') <> 'administrador técnico');
create policy aurora_app_contenido on cambio for all to aurora_app
  using (coalesce(current_setting('app.rol', true), '') <> 'administrador técnico')
  with check (coalesce(current_setting('app.rol', true), '') <> 'administrador técnico');

-- El usuario con el que se conecta la API debe poder asumir el rol de la aplicación (SET ROLE).
do $$ begin execute format('grant aurora_app to %I', current_user); end $$;

insert into supabase_migrations.schema_migrations(version,name) values ('0005','api') on conflict do nothing;
