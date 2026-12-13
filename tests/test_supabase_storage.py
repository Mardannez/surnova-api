from io import BytesIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import pytest
from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.base import ContentFile

from common.storage import SupabaseStorage


@pytest.fixture
def storage():
    return SupabaseStorage("https://project.supabase.co", "server-secret", "surnova-media")


def test_storage_upload_uses_unique_paths_and_public_urls_without_keys(storage):
    with patch.object(storage, "_request", return_value=b"{}") as request:
        first = storage.save("promotions/image.png", ContentFile(b"image"), max_length=100)
        second = storage.save("promotions/image.png", ContentFile(b"image"), max_length=100)
    assert first != second and len(first) <= 100
    assert request.call_args.args[:2] == ("POST", f"object/surnova-media/{second}")
    assert request.call_args.kwargs["content_type"] == "image/png"
    assert (
        storage.url(first)
        == f"https://project.supabase.co/storage/v1/object/public/surnova-media/{first}"
    )
    assert "server-secret" not in storage.url(first)


@pytest.mark.parametrize("name", ["../secret", "/secret", "a/../../secret", "a\\secret"])
def test_storage_rejects_path_traversal(storage, name):
    with pytest.raises(SuspiciousFileOperation):
        storage.url(name)


def test_storage_reads_and_deletes_exact_object(storage):
    with patch.object(storage, "_request", return_value=b"image") as request:
        assert storage.open("products/a.png").read() == b"image"
        assert storage.size("products/a.png") == 5
        storage.delete("products/a.png")
    assert request.call_args.args == ("DELETE", "object/surnova-media")
    assert request.call_args.kwargs["data"] == b'{"prefixes": ["products/a.png"]}'


def test_storage_handles_missing_files_and_redacts_errors(storage):
    opener = MagicMock()
    with patch("common.storage.build_opener", return_value=opener):
        opener.open.side_effect = HTTPError(
            "https://project.supabase.co", 404, "missing", {}, BytesIO()
        )
        assert storage.exists("missing.png") is False
        opener.open.side_effect = HTTPError(
            "https://project.supabase.co",
            400,
            "missing",
            {},
            BytesIO(b'{"statusCode":"404","code":"NoSuchKey"}'),
        )
        assert storage.exists("missing.png") is False
        opener.open.side_effect = HTTPError(
            "https://project.supabase.co", 403, "server-secret", {}, BytesIO()
        )
        with pytest.raises(OSError, match="HTTP 403") as exc:
            storage.open("private.png")
        assert "server-secret" not in str(exc.value)


@pytest.mark.parametrize(
    "url",
    ["http://project.supabase.co", "https://evil.example", "https://project.supabase.co/other"],
)
def test_storage_rejects_unexpected_hosts(url):
    with pytest.raises(ImproperlyConfigured):
        SupabaseStorage(url, "secret", "surnova-media")
