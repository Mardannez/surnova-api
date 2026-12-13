"""Select a database without mixing application settings or copying data."""

from urllib.parse import urlsplit

import environ
from django.core.exceptions import ImproperlyConfigured


def database_config(target, *, legacy_url="", local_url="", supabase_url="", conn_max_age=60):
    if target == "local":
        url = local_url or legacy_url
    elif target == "supabase":
        url = supabase_url
    elif target == "legacy":
        url = legacy_url
    else:
        raise ImproperlyConfigured("DATABASE_TARGET debe ser local o supabase.")
    if not url:
        raise ImproperlyConfigured(f"Falta la conexión para DATABASE_TARGET={target}.")
    try:
        parsed = urlsplit(url)
        port = parsed.port or 5432
        if parsed.scheme not in {"postgres", "postgresql", "pgsql"}:
            raise ValueError
        config = environ.Env.db_url_config(url)
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("La conexión PostgreSQL no es una URL válida.") from exc
    if target == "local" and parsed.hostname not in {"localhost", "127.0.0.1", "::1", "db"}:
        raise ImproperlyConfigured(
            "El perfil local solo permite PostgreSQL local o el servicio db."
        )
    if target == "supabase":
        if not parsed.hostname or not parsed.hostname.endswith((".supabase.co", ".supabase.com")):
            raise ImproperlyConfigured("SUPABASE_DATABASE_URL debe apuntar a Supabase.")
        if port not in {5432, 6543}:
            raise ImproperlyConfigured(
                "Usa el puerto 5432 (sesión/directa) o 6543 (transacciones)."
            )
        if port == 6543 and not parsed.hostname.endswith(".pooler.supabase.com"):
            raise ImproperlyConfigured("El modo transacción requiere el pooler compartido.")
        options = config.setdefault("OPTIONS", {})
        if options.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
            options["sslmode"] = "require"
        if port == 6543:
            options["prepare_threshold"] = None
            config["DISABLE_SERVER_SIDE_CURSORS"] = True
            conn_max_age = 0
    config["CONN_MAX_AGE"] = conn_max_age
    config["CONN_HEALTH_CHECKS"] = True
    config.setdefault("OPTIONS", {}).setdefault("connect_timeout", 10)
    return config
