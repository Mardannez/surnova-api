from config.database import database_config

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK, env

# Tests always use Docker, even while the active application uses Supabase.
DATABASE_TARGET = "local"
DATABASES = {
    "default": database_config(
        "local",
        legacy_url=env("DATABASE_URL", default=""),
        local_url=env("LOCAL_DATABASE_URL", default=""),
        conn_max_age=0,
    )
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {"login": "1000/min", "register": "1000/min", "checkout": "1000/min"},
}  # noqa: F405
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
