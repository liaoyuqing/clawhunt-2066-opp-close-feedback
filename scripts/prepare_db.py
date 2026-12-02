"""Prepare the PostgreSQL 16 database used by the suite and the evidence runs.

The script reads two environment variables:

* OPPCLOSE_ADMIN_DATABASE_URL - a connection to an existing maintenance
  database of the same server, used to create the target database when it is
  still missing,
* OPPCLOSE_DATABASE_URL - the target database the service runs against.

Both are SQLAlchemy URLs.  They are parsed into libpq keyword arguments, so a
password that contains a reserved character does not have to be re-encoded.
The script creates the database if needed and then runs the alembic migration
up to the head revision.  Nothing is dropped, so it is safe to repeat.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import psycopg
from sqlalchemy.engine import make_url


def _url(variable: str) -> str:
    """Return one required environment variable."""
    value = os.environ.get(variable, "").strip()
    if not value:
        raise SystemExit(variable + " is required")
    return value


def target_dsn() -> str:
    """Return the target database URL, refusing to guess one."""
    return _url("OPPCLOSE_DATABASE_URL")


def admin_dsn() -> str:
    """Return the maintenance database URL, refusing to guess one."""
    return _url("OPPCLOSE_ADMIN_DATABASE_URL")


def connect(url_text: str):
    """Open a libpq connection from a SQLAlchemy URL."""
    parsed = make_url(url_text)
    options = parsed.translate_connect_args()
    options["dbname"] = options.pop("database", None)
    options["user"] = options.pop("username", None)
    options = {key: value for key, value in options.items() if value is not None}
    options["connect_timeout"] = 10
    return psycopg.connect(**options)


def database_name(url_text: str) -> str:
    """Extract the database name from a URL."""
    return make_url(url_text).database or ""


def ensure_database() -> str:
    """Create the target database when it does not exist yet."""
    name = database_name(target_dsn())
    with connect(admin_dsn()) as connection:
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute("select 1 from pg_database where datname = %s", (name,))
            if cursor.fetchone() is None:
                cursor.execute('create database "' + name + '"')
                print("created database: " + name)
            else:
                print("database already present: " + name)
    return name


def upgrade() -> None:
    """Run the alembic migration up to the head revision."""
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(ROOT),
        env={**os.environ},
        capture_output=True,
        text=True,
    )
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    print("alembic upgrade head: exit " + str(completed.returncode))
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def report() -> None:
    """Print the tables of the freshly prepared schema."""
    with connect(target_dsn()) as connection:
        with connection.cursor() as cursor:
            cursor.execute("select version()")
            print("server: " + cursor.fetchone()[0].split(" on ")[0])
            cursor.execute(
                "select table_name from information_schema.tables "
                "where table_schema = 'public' order by table_name"
            )
            tables = [row[0] for row in cursor.fetchall()]
            print("tables on " + database_name(target_dsn()) + ": " + str(len(tables)))
            for table in tables:
                cursor.execute('select count(*) from "' + table + '"')
                print("  " + table + ": " + str(cursor.fetchone()[0]) + " rows")
    print("READY")


def main() -> int:
    """Prepare the database and report the result."""
    name = ensure_database()
    print("target database: " + name)
    upgrade()
    report()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
