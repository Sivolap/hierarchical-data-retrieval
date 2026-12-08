import json
from collections.abc import Iterator
from concurrent.futures import Future
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import TupleRow
from typer.testing import CliRunner

from tnsr_org.domain.models import ImportResult, NodeType, OrgNode
from tnsr_org.domain.validation import validate_snapshot
from tnsr_org.infrastructure.json_loader import JsonDataSource
from tnsr_org.infrastructure.postgres import PostgresOrgRepository
from tnsr_org.presentation.cli import app


@pytest.fixture
def database(
    postgres_database: tuple[str, psycopg.Connection[TupleRow]],
    schema_ddl: sql.SQL,
) -> Iterator[tuple[str, psycopg.Connection[TupleRow]]]:
    """Use an empty org_test database and clean up after the test."""
    _, observer = postgres_database
    with observer.transaction():
        observer.execute(schema_ddl)
    assert (
        observer.execute("SELECT id FROM tnsr.org_nodes LIMIT 1").fetchone()
        is None
    ), "Repository tests require an empty table"
    try:
        yield postgres_database
    finally:
        observer.execute("TRUNCATE tnsr.org_nodes")


@pytest.fixture
def cli_runner(
    database: tuple[str, psycopg.Connection[TupleRow]],
    monkeypatch: pytest.MonkeyPatch,
) -> CliRunner:
    """Run CLI commands against the isolated test database."""
    dsn, _ = database
    monkeypatch.setenv("DATABASE_URL", dsn)
    return CliRunner()


@pytest.fixture
def imported_example(cli_runner: CliRunner, example_path: Path) -> None:
    """Import the example before exercising a follow-up command."""
    result = cli_runner.invoke(app, ["import", str(example_path)])
    assert result.exit_code == 0, result.output


def test_cli_import_is_idempotent(
    database: tuple[str, psycopg.Connection[TupleRow]],
    cli_runner: CliRunner,
    example_path: Path,
    example_records: list[dict[str, object]],
    tmp_path: Path,
) -> None:
    """Import the example and skip writes when only the JSON order changes."""
    _, observer = database
    initial = cli_runner.invoke(app, ["import", str(example_path)])
    assert initial.exit_code == 0, initial.output
    assert initial.stdout == "Added: 19, updated: 0, deleted: 0\n"
    select_row_versions = (
        "SELECT id, xmin::text FROM tnsr.org_nodes ORDER BY id"
    )
    row_versions_before_repeat = observer.execute(
        select_row_versions
    ).fetchall()
    assert len(row_versions_before_repeat) == 19

    path = tmp_path / "snapshot.json"
    reordered = [
        {"Meta": "Не используется", **dict(reversed(record.items()))}
        for record in reversed(example_records)
    ]
    path.write_text(json.dumps(reordered), encoding="utf-8")
    repeat = cli_runner.invoke(app, ["import", str(path)])
    assert repeat.exit_code == 0, repeat.output
    assert repeat.stdout == "Added: 0, updated: 0, deleted: 0\n"
    assert (
        observer.execute(select_row_versions).fetchall()
        == row_versions_before_repeat
    )


@pytest.mark.usefixtures("imported_example")
def test_cli_lists_office_employees(cli_runner: CliRunner) -> None:
    """List employees only from the office of the requested employee."""
    for employee_id, expected in (
        (3, "Иванов\nСидоров\nПетров\n"),
        (
            13,
            "Винтиков\nШпунтиков\nБелова\nКрылова\nПетрова\nИванова\nМорозов\n",
        ),
    ):
        found = cli_runner.invoke(app, ["employees", str(employee_id)])
        assert found.exit_code == 0, found.output
        assert found.stdout == expected
        assert found.stderr == ""


@pytest.mark.usefixtures("imported_example")
def test_cli_rejects_non_employee_ids(cli_runner: CliRunner) -> None:
    """Report an error for an office, department, or nonexistent ID."""
    for invalid_id in ("1", "2", "999"):
        missing = cli_runner.invoke(app, ["employees", invalid_id])
        assert missing.exit_code == 1
        assert missing.stdout == ""
        assert f"for ID {invalid_id}" in missing.stderr


@pytest.mark.usefixtures("imported_example")
def test_cli_updates_department_name(
    database: tuple[str, psycopg.Connection[TupleRow]],
    cli_runner: CliRunner,
    example_path: Path,
    example_records: list[dict[str, object]],
    tmp_path: Path,
) -> None:
    """Update a department and restore it from the original snapshot."""
    _, observer = database
    new_name = "Новый отдел"
    renamed = [
        record | {"Name": new_name} if record["id"] == 2 else record
        for record in example_records
    ]
    path = tmp_path / "renamed.json"
    path.write_text(json.dumps(renamed), encoding="utf-8")
    select_name = "SELECT name FROM tnsr.org_nodes WHERE id = 2"

    for snapshot, expected_name in (
        (path, new_name),
        (example_path, example_records[1]["Name"]),
    ):
        edited = cli_runner.invoke(app, ["import", str(snapshot)])
        assert edited.exit_code == 0, edited.output
        assert edited.stdout == "Added: 0, updated: 1, deleted: 0\n"
        assert observer.execute(select_name).fetchone() == (expected_name,)


@pytest.mark.usefixtures("imported_example")
def test_cli_deletes_employee_missing_from_snapshot(
    database: tuple[str, psycopg.Connection[TupleRow]],
    cli_runner: CliRunner,
    example_records: list[dict[str, object]],
    tmp_path: Path,
) -> None:
    """Remove an employee omitted from the replacement snapshot."""
    _, observer = database
    remaining = [record for record in example_records if record["id"] != 3]
    path = tmp_path / "without_employee.json"
    path.write_text(json.dumps(remaining), encoding="utf-8")

    deleted = cli_runner.invoke(app, ["import", str(path)])
    assert deleted.exit_code == 0, deleted.output
    assert deleted.stdout == "Added: 0, updated: 0, deleted: 1\n"
    assert (
        observer.execute(
            "SELECT id FROM tnsr.org_nodes WHERE id = 3"
        ).fetchone()
        is None
    )


@pytest.mark.usefixtures("imported_example")
def test_cli_hides_counters_on_commit_failure(
    database: tuple[str, psycopg.Connection[TupleRow]],
    cli_runner: CliRunner,
    example_records: list[dict[str, object]],
    tmp_path: Path,
) -> None:
    """A deferred constraint can reject an import at commit time."""
    _, observer = database
    select_rows = "SELECT * FROM tnsr.org_nodes ORDER BY id"
    previous = observer.execute(select_rows).fetchall()
    conflicting_records = [
        *example_records,
        {"id": 21, "ParentId": 2, "Name": "Иванов", "Type": 3},
    ]
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(conflicting_records), encoding="utf-8")

    observer.execute(
        "ALTER TABLE tnsr.org_nodes ADD CONSTRAINT test_unique_name "
        "UNIQUE (name) DEFERRABLE INITIALLY DEFERRED"
    )
    try:
        rejected = cli_runner.invoke(app, ["import", str(path)])
        assert rejected.exit_code == 1
        assert rejected.stdout == ""
        assert "The PostgreSQL operation failed" in rejected.stderr
        assert observer.execute(select_rows).fetchall() == previous
    finally:
        observer.execute(
            "ALTER TABLE tnsr.org_nodes DROP CONSTRAINT test_unique_name"
        )


def test_concurrent_snapshots(
    database: tuple[str, psycopg.Connection[TupleRow]],
    example_path: Path,
) -> None:
    """The second import waits for the first even on an empty table."""
    dsn, observer = database
    first_snapshot = validate_snapshot(
        JsonDataSource(example_path).load_nodes()
    )
    second_snapshot = {99: OrgNode(99, None, "Другой офис", NodeType.OFFICE)}
    writer_dsn = make_conninfo(
        dsn, connect_timeout=5, options="-c statement_timeout=15000"
    )
    select_ids = "SELECT id FROM tnsr.org_nodes ORDER BY id"
    observer.execute("SET statement_timeout = '15s'")
    second_result: Future[ImportResult] = Future()
    with psycopg.connect(writer_dsn) as first:
        first.isolation_level = psycopg.IsolationLevel.READ_COMMITTED
        second = psycopg.connect(writer_dsn)
        second_pid = second.info.backend_pid

        def commit_second_snapshot() -> None:
            """Apply and commit the replacement using the worker connection."""
            try:
                with second:
                    second.isolation_level = (
                        psycopg.IsolationLevel.READ_COMMITTED
                    )
                    result = PostgresOrgRepository(second).sync_snapshot(
                        second_snapshot
                    )
            except BaseException as error:
                second_result.set_exception(error)
            else:
                second_result.set_result(result)

        worker = Thread(target=commit_second_snapshot, daemon=True)
        try:
            with first.transaction():
                assert PostgresOrgRepository(first).sync_snapshot(
                    first_snapshot
                ) == ImportResult(19, 0, 0)
                worker.start()
                _wait_for_block(observer, second_pid, first.info.backend_pid)
                assert observer.execute(select_ids).fetchall() == []

            assert second_result.result(timeout=5) == ImportResult(1, 0, 19)
        finally:
            if worker.ident is None:
                second.close()
            elif not second_result.done():
                observer.execute(
                    "SELECT pg_terminate_backend(%s)", (second_pid,)
                )
                worker.join(timeout=1)

    assert observer.execute(select_ids).fetchall() == [(99,)]


def _wait_for_block(
    conn: psycopg.Connection[TupleRow], waiting: int, blocker: int
) -> None:
    """Wait for PostgreSQL to confirm the lock wait before the deadline."""
    deadline = monotonic() + 5
    while monotonic() < deadline:
        blocked = conn.execute(
            "SELECT %s = ANY(pg_blocking_pids(%s))", (blocker, waiting)
        ).fetchone()
        if blocked == (True,):
            return
        sleep(0.01)
    pytest.fail(f"Connection {waiting} did not wait for blocker {blocker}")
