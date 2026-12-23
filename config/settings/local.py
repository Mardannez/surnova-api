import mimetypes

from .base import *  # noqa: F403
from .base import env

DEBUG = env.bool("DJANGO_DEBUG", default=False)
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")

# Windows may omit WebP from the MIME registry used by Django's media server.
mimetypes.add_type("image/webp", ".webp")
