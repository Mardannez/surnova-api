import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from packaging.requirements import Requirement


def test_vercel_runtime_dependencies_match_requirements():
    root = Path(__file__).resolve().parents[1]
    metadata = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    expected = {
        str(Requirement(line))
        for line in (root / "requirements/base.txt").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith(("-", "#"))
    }
    assert {str(Requirement(item)) for item in metadata["project"]["dependencies"]} == expected


def test_vercel_uses_shared_cache_remote_storage_and_no_persistent_connections():
    environment = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.vercel",
        "DATABASE_TARGET": "supabase",
        "SUPABASE_DATABASE_URL": "postgresql://postgres.ref:test-password@aws-0-region.pooler.supabase.com:6543/postgres",
        "DJANGO_SECRET_KEY": "testing-only-" * 8,
        "DJANGO_CACHE_BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "DJANGO_CACHE_LOCATION": "surnova_cache",
        "DJANGO_MEDIA_STORAGE": "common.storage.SupabaseStorage",
        "SUPABASE_URL": "https://project.supabase.co",
        "SUPABASE_SECRET_KEY": "testing-only",
        "VERCEL_URL": "surnova-example.vercel.app",
        "DJANGO_TRUST_PROXY_SSL_HEADER": "True",
    }
    script = """
import importlib, json, django
# Vercel serializes application settings before django.setup().
module = importlib.import_module('config.settings.vercel')
json.dumps({name: getattr(module, name) for name in dir(module) if name.isupper()}, default=str)
django.setup()
from django.conf import settings as s
from django.core.files.storage import default_storage
assert not s.DEBUG
assert s.DATABASES['default']['CONN_MAX_AGE'] == 0
assert s.DATABASES['default']['DISABLE_SERVER_SIDE_CURSORS']
assert s.DATABASES['default']['OPTIONS']['prepare_threshold'] is None
assert s.CACHES['default']['BACKEND'] == 'django.core.cache.backends.db.DatabaseCache'
assert 'surnova-example.vercel.app' in s.ALLOWED_HOSTS
assert s.SECURE_PROXY_SSL_HEADER == ('HTTP_X_FORWARDED_PROTO', 'https')
assert default_storage.url('image.png').startswith('https://project.supabase.co/')
print(json.dumps({'ok': True}))
"""
    result = subprocess.run(
        [sys.executable, "-c", script], env=environment, capture_output=True, text=True, check=True
    )
    assert json.loads(result.stdout)["ok"]
