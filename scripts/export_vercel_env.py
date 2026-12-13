"""Export server-only Vercel Production settings to an ignored local file."""

import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import environ

ROOT = Path(__file__).resolve().parents[1]


def main():
    environ.Env.read_env(ROOT / ".env", overwrite=False)
    parsed = urlsplit(os.environ.get("SUPABASE_DATABASE_URL", ""))
    if not parsed.hostname or not parsed.hostname.endswith(".pooler.supabase.com"):
        sys.exit("Usa la conexión Session pooler en .env para preparar el perfil serverless.")
    query = dict(parse_qsl(parsed.query))
    if query.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
        query["sslmode"] = "require"
    netloc = f"{parsed.username}:{parsed.password}@{parsed.hostname}:6543"
    database_url = urlunsplit((parsed.scheme, netloc, parsed.path, urlencode(query), ""))
    project_url = os.environ.get("SUPABASE_URL", "")
    if not project_url:
        jwks = urlsplit(os.environ.get("SUPABASE_JWKS_URL", ""))
        if jwks.scheme == "https" and jwks.hostname and jwks.hostname.endswith(".supabase.co"):
            project_url = "https://" + jwks.hostname
    if not project_url or not os.environ.get("SUPABASE_SECRET_KEY"):
        sys.exit("Faltan la URL del proyecto o SUPABASE_SECRET_KEY; no se exportaron valores.")
    values = {
        "DJANGO_SETTINGS_MODULE": "config.settings.vercel",
        "DJANGO_SECRET_KEY": os.environ.get("DJANGO_SECRET_KEY", ""),
        "DJANGO_DEBUG": "False",
        "DATABASE_TARGET": "supabase",
        "SUPABASE_DATABASE_URL": database_url,
        "SUPABASE_URL": project_url,
        "SUPABASE_SECRET_KEY": os.environ["SUPABASE_SECRET_KEY"],
        "SUPABASE_STORAGE_BUCKET": "surnova-media",
        "DJANGO_MEDIA_STORAGE": "common.storage.SupabaseStorage",
        "DJANGO_CACHE_BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "DJANGO_CACHE_LOCATION": "surnova_cache",
        "DATABASE_CONN_MAX_AGE": "0",
        "DJANGO_TRUST_PROXY_SSL_HEADER": "True",
        "CORS_ALLOWED_ORIGINS": "https://www.surnovatech.com",
        "CSRF_TRUSTED_ORIGINS": "https://www.surnovatech.com",
    }
    if len(values["DJANGO_SECRET_KEY"]) < 50:
        sys.exit("Falta un DJANGO_SECRET_KEY seguro; no se exportaron valores.")
    destination = ROOT / ".artifacts/vercel-production.env"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(
        "\n".join(f"{key}={json.dumps(value)}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    print(
        "Preparado .artifacts/vercel-production.env. Contiene secretos: no publicar ni copiar al frontend."
    )


if __name__ == "__main__":
    main()
