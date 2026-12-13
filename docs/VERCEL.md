# Publicar SURNOVA-API en Vercel

El frontend Next.js sigue separado en `https://www.surnovatech.com`. Este repositorio despliega Django/API/Admin y utiliza el proyecto Supabase **surnovadb**, base PostgreSQL interna `postgres`.

## Configuración incluida

- Preset nativo Django, entrada `config.wsgi:application`, Python 3.12 y dependencias declaradas en `pyproject.toml`, que Vercel prioriza. Se mantienen alineadas con `requirements/base.txt`; `requirements.txt` sigue disponible para instalaciones con pip.
- `config.settings.vercel`: DEBUG desactivado, HTTPS, cookies seguras y conexiones sin persistencia.
- Pooler de transacciones (6543), sin prepared statements ni cursores de servidor. Session pooler (5432) se mantiene para migraciones desde el equipo.
- Caché compartida de Django en PostgreSQL (`surnova_cache`), protegida con RLS y sin permisos de `anon`/`authenticated`. No requiere contratar Redis.
- Supabase Storage para imágenes; el bucket público dedicado `surnova-media` contiene solo imágenes públicas del catálogo.
- Vercel ejecuta `collectstatic` automáticamente y sirve los estáticos de Admin desde su CDN. No subas `staticfiles/` ni uses `runserver` en el servidor.
- `.gitignore` y `.vercelignore` excluyen secretos, respaldos, imágenes locales y artefactos.

## Preparación inicial

Antes de producción, respalda Supabase y aplica deliberadamente la migración de caché:

```powershell
cd C:\surnova-api
.\.venv\Scripts\python.exe scripts/use_database.py supabase
.\.venv\Scripts\python.exe manage.py migrate --plan
.\.venv\Scripts\python.exe manage.py migrate
```

No ejecutes migraciones en cada build o Preview. Para copiar las imágenes referenciadas:

```powershell
.\.venv\Scripts\python.exe scripts/upload_media_to_supabase.py
.\.venv\Scripts\python.exe scripts/upload_media_to_supabase.py --apply
```

El primer comando solo revisa. `--apply` crea el bucket si falta, sube imágenes, verifica su contenido y acceso público, y conserva los nombres de archivo en PostgreSQL. No sobrescribe archivos remotos diferentes ni convierte un bucket privado existente en público. Las copias locales permanecen disponibles para Docker.

## Crear el proyecto en Vercel

1. **Add New → Project**: importa `Mardannez/surnova-api`.
2. Framework: **Django**; Root Directory: raíz del repositorio; comandos predeterminados del preset.
3. Configuración Git: **Production Branch = develop**, para publicar la rama solicitada. Los siguientes pushes a develop actualizarán producción. No hace falta fusionar main para este flujo.
4. Elige una región de funciones próxima a Supabase.
5. Configura las variables del entorno **Production** antes del despliegue. No compartas la base ni los secretos de producción con los Previews de otras ramas.

## Variables de Production

Ejecuta localmente:

```powershell
.\.venv\Scripts\python.exe scripts/export_vercel_env.py
```

Importa `.artifacts/vercel-production.env` en las variables de entorno de Vercel. El archivo contiene secretos y está excluido de Git; no lo publiques, no lo copies al frontend ni uses `NEXT_PUBLIC_*` para estos valores. El exportador no modifica el `.env` local.

| Variable | Uso |
| --- | --- |
| `DJANGO_SETTINGS_MODULE` | `config.settings.vercel` |
| `DJANGO_SECRET_KEY` | Secreto estable actual del backend |
| `DATABASE_TARGET` | `supabase` |
| `SUPABASE_DATABASE_URL` | Pooler compartido, puerto 6543 y TLS |
| `SUPABASE_URL` | URL HTTPS del proyecto |
| `SUPABASE_SECRET_KEY` | Clave secreta de servidor para Storage |
| `SUPABASE_STORAGE_BUCKET` | `surnova-media` |
| `DJANGO_MEDIA_STORAGE` | `common.storage.SupabaseStorage` |
| `DJANGO_CACHE_BACKEND` | `django.core.cache.backends.db.DatabaseCache` |
| `DJANGO_CACHE_LOCATION` | `surnova_cache` |
| `DATABASE_CONN_MAX_AGE` | `0` |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_TRUST_PROXY_SSL_HEADER` | `True` |
| `CORS_ALLOWED_ORIGINS` | `https://www.surnovatech.com` |
| `CSRF_TRUSTED_ORIGINS` | `https://www.surnovatech.com` |

El exportador conserva el usuario/host del pooler y selecciona el puerto de transacciones. La configuración añade automáticamente los hosts exactos de `VERCEL_URL`, `VERCEL_PROJECT_PRODUCTION_URL` y `VERCEL_BRANCH_URL`. Si agregas un dominio propio para la API, añádelo también en `DJANGO_ALLOWED_HOSTS`, sin protocolo ni barra final. Cambiar variables requiere un nuevo despliegue.

`scripts/use_database.py` cambia únicamente el entorno local, no la configuración del proyecto Vercel. Las pruebas siguen utilizando Docker.

## Verificar y conectar el frontend

Usando la URL HTTPS real entregada por Vercel, verifica `/api/docs/`, `/api/v1/products/`, `/api/v1/main-promotions/` y `/admin/login/`. Comprueba estilos de Admin, imágenes de Storage, login JWT y rechazo de perfil/pedidos sin autenticación. Una nueva subida desde Admin debe persistir tras otro despliegue.

El perfil limita imágenes a 4 MB para dejar margen al multipart dentro del límite de payload de Vercel; el entorno local conserva 5 MB. Los archivos privados no deben subirse al bucket público del catálogo.

En el proyecto Next.js, configura la URL real de la API y vuelve a desplegar el frontend. No agregues aquí su código. Revisa Deployment Protection si Vercel devuelve una página de acceso en lugar de JSON: las llamadas públicas del frontend deben poder alcanzar Django.

## Actualizaciones posteriores

Desarrolla/prueba en Docker y publica código y migraciones en develop. Antes de cada release respalda Supabase y aplica las migraciones revisadas con Session pooler. Los cambios que eliminan/renombran campos requieren despliegues compatibles por etapas. Conserva el secreto JWT entre despliegues. No ejecutes `seed_demo` contra producción.

Fuentes: [Django en Vercel](https://vercel.com/docs/frameworks/full-stack/django), [Python](https://vercel.com/docs/functions/runtimes/python), [límites](https://vercel.com/docs/functions/limitations), [conexiones Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres).
