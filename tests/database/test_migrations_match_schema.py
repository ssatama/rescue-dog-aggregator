"""The migrations and schema.sql build the same database (#864).

CI and laptops are built from schema.sql, production through Alembic. A
migration that fails, or a change made to only one of the two, used to show
up in production first.
"""

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import psycopg2
import pytest

from config import DB_CONFIG

ROOT = Path(__file__).resolve().parents[2]
FROM_SCHEMA_SQL, FROM_MIGRATIONS = "test_from_schema_sql", "test_from_migrations"

# Every column, index, constraint and extension, by what it is and not by its order in the table
CATALOG = """
    SELECT 'column ' || attrelid::regclass || '.' || attname, concat_ws(' ', format_type(atttypid, atttypmod), 'not null=' || attnotnull, pg_get_expr(adbin, adrelid))
      FROM pg_attribute JOIN pg_class ON pg_class.oid = attrelid LEFT JOIN pg_attrdef ON adrelid = attrelid AND adnum = attnum
     WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND attnum > 0 AND NOT attisdropped
    UNION ALL SELECT 'index ' || indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'
    UNION ALL SELECT 'constraint ' || conrelid::regclass || '.' || conname, pg_get_constraintdef(oid)
      FROM pg_constraint WHERE connamespace = 'public'::regnamespace
    UNION ALL SELECT 'extension ' || extname, '' FROM pg_extension
"""


def _run(database: str, *statements: str) -> list[tuple]:
    """Run the statements on their own, as CREATE DATABASE needs; the last one's rows."""
    connection = psycopg2.connect(host=DB_CONFIG["host"], user=DB_CONFIG["user"], password=DB_CONFIG["password"], dbname=database)
    connection.autocommit = True
    with closing(connection), connection.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)
        return cursor.fetchall() if cursor.description else []


def _catalog(database: str) -> dict[str, str]:
    # Alembic's own table is only in the migrated database
    return {name: definition for name, definition in _run(database, CATALOG) if "alembic_version" not in name}


@pytest.fixture
def two_empty_databases() -> Iterator[None]:
    main = DB_CONFIG["database"]
    [(may_create,)] = _run(main, "SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user")
    if not may_create and not os.environ.get("CI"):
        pytest.skip(f"the {DB_CONFIG['user']} role may not create databases here (ALTER ROLE ... CREATEDB); CI always runs this")
    drop = [f"DROP DATABASE IF EXISTS {name}" for name in (FROM_SCHEMA_SQL, FROM_MIGRATIONS)]
    _run(main, *drop, f"CREATE DATABASE {FROM_SCHEMA_SQL}", f"CREATE DATABASE {FROM_MIGRATIONS}")
    yield
    _run(main, *drop)


@pytest.mark.database
@pytest.mark.integration
def test_migrations_build_what_schema_sql_builds(two_empty_databases):
    _run(FROM_SCHEMA_SQL, (ROOT / "database" / "schema.sql").read_text(encoding="utf-8"))

    # A process of its own, as in production: env.py sets up logging for the whole process
    url = f"postgresql://{DB_CONFIG['user']}:{DB_CONFIG['password']}@{DB_CONFIG['host']}/{FROM_MIGRATIONS}"
    command = [sys.executable, "-m", "alembic", "-c", "migrations/railway/alembic.ini", "upgrade", "head"]
    run = subprocess.run(command, cwd=ROOT, env=os.environ | {"RAILWAY_DATABASE_URL": url}, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr

    assert _catalog(FROM_MIGRATIONS) == _catalog(FROM_SCHEMA_SQL)
