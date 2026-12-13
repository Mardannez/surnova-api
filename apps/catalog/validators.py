from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator


def validate_promotion_link(value: str):
    """Allow website paths and HTTPS links, excluding executable/protocol-relative URLs."""
    if not value:
        return
    if "\\" in value or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValidationError(
            "El enlace no puede contener espacios, controles ni barras invertidas."
        )
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise ValidationError("Enlace inválido.") from exc
    if value.startswith("/") and not value.startswith("//") and not parsed.netloc:
        return
    if parsed.username or parsed.password:
        raise ValidationError("El enlace no puede contener credenciales.")
    URLValidator(schemes=["https"])(value)
