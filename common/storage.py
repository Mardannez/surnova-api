"""Supabase HTTP Storage backend for public catalog images."""

import json
import mimetypes
import os
import posixpath
import re
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@deconstructible
class SupabaseStorage(Storage):
    def __init__(self, project_url=None, secret_key=None, bucket=None):
        self.project_url = (project_url or os.environ.get("SUPABASE_URL", "")).rstrip("/")
        self.secret_key = secret_key or os.environ.get("SUPABASE_SECRET_KEY", "")
        self.bucket = bucket or os.environ.get("SUPABASE_STORAGE_BUCKET", "surnova-media")
        parsed = urlsplit(self.project_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.endswith(".supabase.co")
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.port
            or not self.secret_key
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", self.bucket)
        ):
            raise ImproperlyConfigured(
                "Configura SUPABASE_URL, SUPABASE_SECRET_KEY y SUPABASE_STORAGE_BUCKET."
            )

    def _name(self, name):
        if not name or name.startswith("/") or "\\" in name or ".." in PurePosixPath(name).parts:
            raise SuspiciousFileOperation("Nombre de imagen inválido.")
        return quote(name, safe="/")

    def _request(self, method, path, *, data=None, content_type=None, missing_ok=False):
        headers = {"apikey": self.secret_key}
        if content_type:
            headers["Content-Type"] = content_type
        request = Request(
            self.project_url + "/storage/v1/" + path, data=data, headers=headers, method=method
        )
        try:
            with build_opener(NoRedirect()).open(request, timeout=25) as response:
                return response.read()
        except HTTPError as exc:
            if missing_ok and exc.code in {400, 404}:
                try:
                    error = json.loads(exc.read())
                except (ValueError, UnicodeError):
                    error = {}
                # Storage sometimes wraps S3-style 404s in an HTTP 400 response.
                if exc.code == 404 or str(error.get("statusCode")) == "404":
                    return None
            raise OSError(f"Supabase Storage respondió HTTP {exc.code}.") from None
        except URLError:
            raise OSError("No se pudo conectar con Supabase Storage.") from None

    def _open(self, name, mode="rb"):
        if mode != "rb":
            raise ValueError("Solo se permite lectura binaria.")
        data = self._request("GET", f"object/authenticated/{self.bucket}/{self._name(name)}")
        return ContentFile(data, name=name)

    def get_available_name(self, name, max_length=None):
        self._name(name)
        directory, filename = posixpath.split(name)
        stem, extension = posixpath.splitext(filename)
        suffix = "-" + uuid4().hex
        if max_length is not None:
            budget = max_length - len(directory) - bool(directory) - len(extension) - len(suffix)
            if budget < 1:
                raise SuspiciousFileOperation("Nombre de imagen demasiado largo.")
            stem = stem[:budget]
        return posixpath.join(directory, stem + suffix + extension)

    def _save(self, name, content):
        self._request(
            "POST",
            f"object/{self.bucket}/{self._name(name)}",
            data=content.read(),
            content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
        )
        return name

    def exists(self, name):
        return (
            self._request(
                "GET", f"object/authenticated/{self.bucket}/{self._name(name)}", missing_ok=True
            )
            is not None
        )

    def size(self, name):
        return len(self._request("GET", f"object/authenticated/{self.bucket}/{self._name(name)}"))

    def delete(self, name):
        self._name(name)
        self._request(
            "DELETE",
            f"object/{self.bucket}",
            data=json.dumps({"prefixes": [name]}).encode(),
            content_type="application/json",
        )

    def url(self, name):
        return f"{self.project_url}/storage/v1/object/public/{self.bucket}/{self._name(name)}"
