from django.db import migrations


def protect_cache(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("ALTER TABLE surnova_cache ENABLE ROW LEVEL SECURITY")
        cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
        for (role,) in cursor.fetchall():
            cursor.execute(f'REVOKE ALL ON TABLE surnova_cache FROM "{role}"')


class Migration(migrations.Migration):
    dependencies = [("users", "0001_initial")]
    operations = [
        migrations.RunSQL(
            sql=(
                "CREATE TABLE surnova_cache (cache_key varchar(255) PRIMARY KEY, "
                "value text NOT NULL, expires timestamp with time zone NOT NULL); "
                "CREATE INDEX surnova_cache_expires ON surnova_cache (expires);"
            ),
            reverse_sql="DROP TABLE surnova_cache;",
        ),
        migrations.RunPython(protect_cache, migrations.RunPython.noop),
    ]
