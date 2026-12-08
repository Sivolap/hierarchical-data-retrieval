"""Exercise SQL on a dedicated PostgreSQL 10.23 database."""

from collections.abc import Iterator

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import TupleRow

from tnsr_org.domain.models import Employee
from tnsr_org.infrastructure.postgres import PostgresOrgRepository


@pytest.fixture
def db(
    postgres_database: tuple[str, psycopg.Connection[TupleRow]],
    schema_ddl: sql.SQL,
    example_records: list[dict[str, object]],
) -> Iterator[psycopg.Connection[TupleRow]]:
    """Load the example in a transaction that rolls back after the test."""
    _, conn = postgres_database
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL statement_timeout = '5s'")
        conn.execute(schema_ddl)
        conn.execute("TRUNCATE tnsr.org_nodes")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO tnsr.org_nodes (id, parent_id, name,"
                " node_type) VALUES (%s, %s, %s, %s)",
                [
                    (node["id"], node["ParentId"], node["Name"], node["Type"])
                    for node in reversed(example_records)
                ],
            )
        conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
        yield conn


def test_move_department(db: psycopg.Connection[TupleRow]) -> None:
    """Moving a department changes the office of all its employees."""
    db.execute("UPDATE tnsr.org_nodes SET parent_id = 1 WHERE id = 12")
    result = PostgresOrgRepository(db).list_office_employees(13)
    assert [employee.id for employee in result] == [3, 4, 6, 13, 14]


def test_duplicate_names(db: psycopg.Connection[TupleRow]) -> None:
    """Return both employees when names are duplicated within an office."""
    db.execute("UPDATE tnsr.org_nodes SET name = 'Иванов' WHERE id = 4")
    assert PostgresOrgRepository(db).list_office_employees(3) == [
        Employee(3, "Иванов"),
        Employee(4, "Иванов"),
        Employee(6, "Петров"),
    ]


def test_cycle(db: psycopg.Connection[TupleRow]) -> None:
    """Finish the lookup even when a department's parent chain has a cycle."""
    db.execute("UPDATE tnsr.org_nodes SET parent_id = 12 WHERE id = 11")
    assert PostgresOrgRepository(db).list_office_employees(13) == []


def test_repeat_schema(
    db: psycopg.Connection[TupleRow], schema_ddl: sql.SQL
) -> None:
    """Reapplying the schema preserves the imported nodes."""
    db.execute(schema_ddl)
    assert db.execute("SELECT count(*) FROM tnsr.org_nodes").fetchone() == (
        19,
    )


def test_positive_id_is_enforced_by_database(
    db: psycopg.Connection[TupleRow],
) -> None:
    """The database rejects a nonpositive ID on direct insertion."""
    with (
        pytest.raises(psycopg.errors.CheckViolation) as raised,
        db.transaction(),
    ):
        db.execute(
            "INSERT INTO tnsr.org_nodes (id, name, node_type) "
            "VALUES (0, 'Офис', 1)"
        )
    assert raised.value.diag.constraint_name == "org_nodes_id_positive"
