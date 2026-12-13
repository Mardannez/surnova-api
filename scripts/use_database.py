"""Validate and select local/Supabase in .env; never migrate or copy records."""

import argparse
import os
import re
import sys
from pathlib import Path

import environ
import psycopg
from django.core.exceptions import ImproperlyConfigured

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config.database import database_config  # noqa: E402


def select_target(path, target):
    text = path.read_text(encoding="utf-8")
    pattern = r"(?m)^(?:export\s+)?DATABASE_TARGET\s*=.*$"
    if re.search(pattern, text):
        text = re.sub(pattern, f"DATABASE_TARGET={target}", text)
    else:
        text = text.rstrip("\n") + f"\nDATABASE_TARGET={target}\n"
    temporary = path.with_name(".env.switching")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["local", "supabase"])
    args = parser.parse_args()
    path = ROOT / ".env"
    if not path.is_file():
        parser.exit(1, "Falta el archivo .env del proyecto.\n")
    inherited_target = os.environ.get("DATABASE_TARGET")
    environ.Env.read_env(path, overwrite=False)
    try:
        config = database_config(
            args.target,
            legacy_url=os.environ.get("DATABASE_URL", ""),
            local_url=os.environ.get("LOCAL_DATABASE_URL", ""),
            supabase_url=os.environ.get("SUPABASE_DATABASE_URL", ""),
        )
        params = {
            "host": config["HOST"],
            "port": config["PORT"] or 5432,
            "dbname": config["NAME"],
            "user": config["USER"],
            "password": config["PASSWORD"],
            **config.get("OPTIONS", {}),
        }
        with psycopg.connect(**params) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database(), to_regclass('public.django_migrations')")
                database, migrations = cursor.fetchone()
                if args.target == "supabase" and not migrations:
                    parser.exit(
                        1, "Supabase responde, pero falta migrar SURNOVA. No se cambió .env.\n"
                    )
        select_target(path, args.target)
    except (ImproperlyConfigured, psycopg.Error):
        parser.exit(
            1, "No se pudo validar el destino. Revisa la URL y la conexión. No se cambió .env.\n"
        )
    print(f"DATABASE_TARGET={args.target}; base conectada: {database}.")
    print("Reinicia Django para aplicar el cambio. No se copiaron ni sincronizaron datos.")
    if inherited_target and inherited_target != args.target:
        print("Si definiste DATABASE_TARGET en PowerShell, elimina ese override para usar .env.")


if __name__ == "__main__":
    main()
