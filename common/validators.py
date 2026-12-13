from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


def validate_image(upload):
    max_bytes = getattr(settings, "MAX_IMAGE_UPLOAD_BYTES", 5 * 1024 * 1024)
    if upload.size > max_bytes:
        raise ValidationError(f"El tamaño máximo es {max_bytes // (1024 * 1024)} MB.")
    if Path(upload.name).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValidationError("Solo se permiten JPEG, PNG y WebP.")
    try:
        upload.open("rb")
        img = Image.open(upload)
        if img.format not in {"JPEG", "PNG", "WEBP"} or img.width * img.height > 20_000_000:
            raise ValidationError("Formato o dimensiones de imagen inválidos.")
        img.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValidationError("Imagen inválida.") from exc
    finally:
        upload.seek(0)
