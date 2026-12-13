# PostgreSQL local y Supabase (surnovadb)

El destino de PostgreSQL se selecciona con `DATABASE_TARGET`. Es independiente del modo de Django (`DJANGO_SETTINGS_MODULE`). Conectarse a una base remota no configura por sí solo un servidor de producción.

## Credenciales

En el `.env` local, excluido de Git:

```dotenv
DATABASE_TARGET=local
DATABASE_URL=postgresql://surnova:LOCAL_PASSWORD@127.0.0.1:54329/surnova
LOCAL_DATABASE_URL=
SUPABASE_DATABASE_URL=postgresql://postgres.PROJECT_REF:ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=require
```

Si `LOCAL_DATABASE_URL` está vacío, el perfil local utiliza `DATABASE_URL`, que debe seguir apuntando a Docker. Si lo completas, tiene prioridad para el perfil local. No sustituyas esa URL por Supabase: conserva ambas credenciales.

`surnovadb` es el nombre del proyecto en Supabase. La base PostgreSQL interna se llama `postgres`, según la cadena proporcionada por Supabase. Conserva el nombre de base, usuario y host reales de **Connect → Session pooler**; no los deduzcas del nombre del proyecto. Codifica los caracteres reservados de la contraseña como parte de la URL.

El perfil Supabase admite puerto 5432 (Session pooler o conexión directa) y 6543 (pooler compartido de transacciones para Vercel), con TLS. En modo transacción se desactivan prepared statements, cursores de servidor y conexiones persistentes. Las migraciones siguen usando Session pooler. La URL HTTPS del proyecto y las claves publishable/secret no sustituyen la conexión PostgreSQL. Django continúa administrando usuarios, contraseñas, permisos, JWT y Admin. No necesita Supabase Auth para este diseño. Consulta [la guía de despliegue Vercel](VERCEL.md) para Storage y caché compartida.

## Cambiar rápidamente de destino

Detén Django con Ctrl+C antes de cambiar, y reinícialo después. El selector comprueba la conexión antes de guardar `DATABASE_TARGET`; si falla, conserva la selección anterior.

**Docker local:**

```powershell
cd C:\surnova-api
docker compose up -d db
.\.venv\Scripts\python.exe scripts/use_database.py local
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

**Supabase:**

```powershell
cd C:\surnova-api
.\.venv\Scripts\python.exe scripts/use_database.py supabase
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

También puedes cambiar únicamente `DATABASE_TARGET=local` o `DATABASE_TARGET=supabase` en `.env` y reiniciar. Si lo definiste en la sesión de PowerShell, esa variable tiene prioridad sobre `.env`; elimina el override con `Remove-Item Env:DATABASE_TARGET -ErrorAction SilentlyContinue`.

**Cambiar de perfil no copia, sincroniza, fusiona ni borra datos.** Cada base evoluciona independientemente. Volver a Docker no descarga los pedidos nuevos de Supabase. No apuntes el frontend directamente a la base: sigue consumiendo Django.

## Migración inicial

La migración inicial usa `pg_dump`/`pg_restore` de PostgreSQL 17 y restaura solo el esquema `public` de Django, con datos, claves y secuencias. No reemplaza los esquemas internos `auth`, `storage`, `realtime` o `vault` de Supabase, ni migra los roles PostgreSQL del equipo local.

El destino debe estar vacío de tablas propias antes de importar. Se conserva Docker y se crea respaldo en `.artifacts/backups/`, excluido de Git. El respaldo incluye el archivo PostgreSQL, las imágenes de `media/` y un manifiesto de verificación. Los respaldos contienen datos privados y hashes de contraseña: no los publiques.

La comprobación compara el contenido de todas las tablas y el estado de las secuencias entre origen y destino. Se activan RLS y se revocan los privilegios de `anon` y `authenticated` sobre las tablas y secuencias; también se revocan sus privilegios predeterminados para tablas futuras creadas por `postgres`. Django accede con el rol servidor de la conexión; los clientes web/app usan los permisos de la API Django, no políticas de Supabase Auth.

Para nuevas tablas en Supabase, activa RLS y comprueba que no haya privilegios para `anon`/`authenticated`. No agregues políticas públicas para usuarios, pedidos, sesiones, tokens o inventario interno. Mantén las claves secretas de Supabase solo en el servidor.

## Cambios futuros y pruebas

Una migración de esquema no sincroniza registros. Tras revisar el plan y respaldar el destino seleccionado, aplica los cambios deliberadamente en cada entorno:

```powershell
.\.venv\Scripts\python.exe manage.py migrate --plan
.\.venv\Scripts\python.exe manage.py migrate
```

Las pruebas del proyecto (`config.settings.test`) seleccionan siempre PostgreSQL local, aunque `DATABASE_TARGET=supabase`. Levanta Docker antes de ejecutarlas:

```powershell
docker compose up -d db
.\.venv\Scripts\python.exe -m pytest -q
```

El modo `config.settings.production` conserva sus requisitos de HTTPS, DEBUG desactivado, secreto seguro y caché compartida. Desplegar el servidor Django requiere configurarlos además de seleccionar Supabase; `runserver` es para desarrollo.

## Imágenes

La copia PostgreSQL traslada los nombres relativos de archivo, no los archivos binarios. `media/` sigue funcionando para desarrollo local. La preparación de Vercel copia las imágenes referenciadas al bucket `surnova-media` y selecciona `common.storage.SupabaseStorage` en el servidor. Cambiar entre las bases no mueve esa carpeta ni descarga subidas nuevas de producción. Las claves de servicio en `.env` no activan Storage automáticamente en el perfil local.

Fuentes: [conexiones PostgreSQL de Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres), [migración desde PostgreSQL](https://supabase.com/kb/guides/migrate-from-postgres), [RLS y privilegios](https://supabase.com/docs/guides/database/postgres/row-level-security).
