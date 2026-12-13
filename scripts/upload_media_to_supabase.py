"""Copy referenced catalog images to a dedicated public bucket without overwriting."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="Create bucket/upload; otherwise just report files."
    )
    args = parser.parse_args()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")
    import django

    django.setup()
    from django.conf import settings
    from django.core.files import File

    from apps.catalog.models import Category, MainPromotion, ProductImage
    from common.storage import SupabaseStorage
    from common.validators import validate_image

    if settings.DATABASE_TARGET != "supabase":
        parser.exit(1, "Selecciona Supabase antes de leer sus referencias de imágenes.\n")
    project_url = os.environ.get("SUPABASE_URL", "")
    if not project_url:
        parsed = urlsplit(os.environ.get("SUPABASE_JWKS_URL", ""))
        if (
            parsed.scheme == "https"
            and parsed.hostname
            and parsed.hostname.endswith(".supabase.co")
        ):
            project_url = "https://" + parsed.hostname
    names = set()
    for model in (Category, MainPromotion, ProductImage):
        names.update(model.objects.exclude(image="").values_list("image", flat=True))
    media_root = Path(settings.MEDIA_ROOT).resolve()
    for name in names:
        path = (media_root / name).resolve()
        if not path.is_relative_to(media_root) or not path.is_file():
            parser.exit(1, "Falta un archivo local referenciado o su ruta es inválida.\n")
        with path.open("rb") as handle:
            validate_image(File(handle))
    if not args.apply:
        print(json.dumps({"referenced_files": sorted(names), "writes": False}, ensure_ascii=True))
        return
    storage = SupabaseStorage(project_url=project_url)
    bucket = storage._request("GET", f"bucket/{storage.bucket}", missing_ok=True)
    if bucket is None:
        storage._request(
            "POST",
            "bucket",
            data=json.dumps(
                {
                    "id": storage.bucket,
                    "name": storage.bucket,
                    "public": True,
                    "file_size_limit": 5 * 1024 * 1024,
                    "allowed_mime_types": ["image/jpeg", "image/png", "image/webp"],
                }
            ).encode(),
            content_type="application/json",
        )
    elif not json.loads(bucket).get("public"):
        parser.exit(1, "El bucket existente es privado; no se cambiará su visibilidad.\n")
    report = []
    for name in sorted(names):
        path = media_root / name
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        existing = storage._request(
            "GET", f"object/authenticated/{storage.bucket}/{storage._name(name)}", missing_ok=True
        )
        if existing is None:
            with path.open("rb") as handle:
                storage._save(name, File(handle))
            state = "uploaded"
        else:
            if hashlib.sha256(existing).hexdigest() != expected:
                parser.exit(1, "Un objeto remoto tiene contenido diferente; no se sobrescribió.\n")
            state = "already_present"
        with urlopen(storage.url(name), timeout=25) as response:
            if hashlib.sha256(response.read()).hexdigest() != expected:
                parser.exit(1, "No se pudo verificar el contenido público de la imagen.\n")
        report.append({"name": name, "state": state, "url": storage.url(name)})
    destination = ROOT / ".artifacts/media-sync-report.json"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "bucket": storage.bucket,
                "images_verified": len(report),
                "database_paths_changed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
