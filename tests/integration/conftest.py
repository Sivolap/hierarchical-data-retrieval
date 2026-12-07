import os
from collections.abc import Iterator
from importlib.resources import files

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import TupleRow


@pytest.fixture(scope="session")
def schema_ddl() -> sql.SQL:
    """Load the same DDL that Compose applies to a new database."""
    schema = files("tnsr_org.infrastructure").joinpath("sql", "01-tnsr.sql")
    return sql.SQL(schema.read_text(encoding="utf-8"))


@pytest.fixture
def postgres_database() -> Iterator[tuple[str, psycopg.Connection[TupleRow]]]:
    """Connect to the dedicated org_test database and verify the server."""
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("SQL tests require TEST_DATABASE_URL")

    with psycopg.connect(dsn, autocommit=True) as conn:
        if conn.info.dbname != "org_test":
            pytest.fail("Integration tests require the org_test database")
        assert conn.info.server_version == 100023
        yield dsn, conn
