import pytest
from django.core.exceptions import ImproperlyConfigured

from config.database import database_config
from scripts.use_database import select_target

LOCAL = "postgresql://surnova:local-password@127.0.0.1:54329/surnova"
REMOTE = (
    "postgresql://postgres.project:remote-password@aws-0-region.pooler.supabase.com:5432/postgres"
)


def test_profiles_select_their_own_credentials_and_enforce_tls():
    local = database_config("local", legacy_url=LOCAL, supabase_url=REMOTE)
    remote = database_config("supabase", legacy_url=LOCAL, supabase_url=REMOTE)
    assert local["HOST"] == "127.0.0.1" and local["NAME"] == "surnova"
    assert local["PASSWORD"] == "local-password"
    assert remote["NAME"] == "postgres" and remote["PASSWORD"] == "remote-password"
    assert remote["OPTIONS"]["sslmode"] == "require"
    assert (
        database_config("supabase", supabase_url=REMOTE + "?sslmode=verify-full")["OPTIONS"][
            "sslmode"
        ]
        == "verify-full"
    )
    assert database_config("local", legacy_url=REMOTE, local_url=LOCAL)["HOST"] == "127.0.0.1"


@pytest.mark.parametrize(
    "target,kwargs",
    [
        ("invalid", {}),
        ("supabase", {"legacy_url": LOCAL}),
        ("local", {"legacy_url": REMOTE}),
        ("supabase", {"supabase_url": "https://project.supabase.co"}),
        ("supabase", {"supabase_url": LOCAL}),
    ],
)
def test_invalid_profiles_never_fall_back_to_another_database(target, kwargs):
    with pytest.raises(ImproperlyConfigured):
        database_config(target, **kwargs)


def test_switch_preserves_credentials_and_does_not_duplicate_selector(tmp_path):
    path = tmp_path / ".env"
    original = f"# settings\nDATABASE_URL={LOCAL}\nSUPABASE_DATABASE_URL={REMOTE}\n"
    path.write_text(original, encoding="utf-8")
    select_target(path, "supabase")
    select_target(path, "local")
    text = path.read_text(encoding="utf-8")
    assert text == original + "DATABASE_TARGET=local\n"
    assert not path.with_name(".env.switching").exists()


def test_django_tests_always_use_local_postgres():
    from config.settings.test import DATABASE_TARGET, DATABASES

    assert DATABASE_TARGET == "local"
    assert DATABASES["default"]["HOST"] in {"127.0.0.1", "localhost", "::1", "db"}


def test_transaction_pooler_disables_session_features():
    config = database_config("supabase", supabase_url=REMOTE.replace(":5432/", ":6543/"))
    assert config["CONN_MAX_AGE"] == 0
    assert config["DISABLE_SERVER_SIDE_CURSORS"] is True
    assert config["OPTIONS"]["prepare_threshold"] is None
