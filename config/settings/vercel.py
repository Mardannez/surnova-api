"""Production settings for Vercel; migrations run separately from builds."""

import os

from django.core.exceptions import ImproperlyConfigured

os.environ.setdefault("DJANGO_CACHE_BACKEND", "django.core.cache.backends.db.DatabaseCache")
os.environ.setdefault("DJANGO_CACHE_LOCATION", "surnova_cache")
os.environ.setdefault("DJANGO_MEDIA_STORAGE", "common.storage.SupabaseStorage")
os.environ.setdefault("DJANGO_TRUST_PROXY_SSL_HEADER", "True")

from .production import *  # noqa: E402, F403
from .production import ALLOWED_HOSTS, DATABASE_TARGET, DATABASES, STORAGES  # noqa: E402

if DATABASE_TARGET != "supabase":
    raise ImproperlyConfigured("Vercel requiere DATABASE_TARGET=supabase.")
if STORAGES["default"]["BACKEND"] != "common.storage.SupabaseStorage":
    raise ImproperlyConfigured("Vercel requiere Supabase Storage para las imágenes.")

DATABASES["default"]["CONN_MAX_AGE"] = 0
MAX_IMAGE_UPLOAD_BYTES = 4 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 4 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 4 * 1024 * 1024
FILE_UPLOAD_TEMP_DIR = "/tmp"

ALLOWED_HOSTS = list(ALLOWED_HOSTS)
for name in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL"):
    hostname = os.environ.get(name, "")
    if hostname and "/" not in hostname and ":" not in hostname:
        ALLOWED_HOSTS.append(hostname)
