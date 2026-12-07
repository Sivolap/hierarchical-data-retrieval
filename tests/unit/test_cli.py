import logging
from importlib.metadata import version
from pathlib import Path
from unittest.mock import Mock, create_autospec

import psycopg
import pytest
from typer.testing import CliRunner

from tnsr_org.application.services import OfficeStaffService
from tnsr_org.bootstrap import AppContainer
from tnsr_org.domain.models import Employee
from tnsr_org.infrastructure.json_loader import JsonDataSource
from tnsr_org.presentation.cli import app

pytestmark = pytest.mark.usefixtures("no_connection")
runner = CliRunner()


@pytest.fixture
def no_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent the command under test from connecting to the database."""

    def fail_connect(*args: object, **kwargs: object) -> None:
        """Fail the test if the command tries to connect."""
        pytest.fail("The command tried to connect to PostgreSQL")

    monkeypatch.setattr(psycopg, "connect", fail_connect)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("LOG_LEVEL", raising=False)


def test_help_and_version_without_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Help and version remain available with invalid environment settings."""
    monkeypatch.setenv("LOG_LEVEL", "invalid")
    help_result = runner.invoke(app, ["--help"])
    assert help_result.exit_code == 0
    for command in ("import", "employees"):
        assert command in help_result.stdout
        assert runner.invoke(app, [command, "--help"]).exit_code == 0

    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout == f"{version('tnsr-org-cli')}\n"
    assert result.stderr == ""


def test_invalid_snapshot_without_connection(tmp_path: Path) -> None:
    """Reject an invalid snapshot before checking connection settings."""
    invalid = tmp_path / "empty.json"
    invalid.write_text("[]", encoding="utf-8")
    result = runner.invoke(app, ["import", str(invalid)])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Snapshot is empty" in result.stderr


@pytest.mark.parametrize("employee_id", ["-1", "0", "2147483648"])
def test_employee_id_outside_range(employee_id: str) -> None:
    """Reject an out-of-range employee ID before connecting."""
    result = runner.invoke(app, ["employees", employee_id])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Employee ID must be an integer from 1 to 2147483647" in (
        result.stderr
    )


@pytest.mark.parametrize(
    ("level", "flags", "expected_level"),
    [
        ("  info  ", [], logging.INFO),
        ("invalid", ["--verbose"], logging.DEBUG),
    ],
)
def test_log_level_precedence(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    level: str,
    flags: list[str],
    expected_level: int,
) -> None:
    """Honor case-insensitive log levels and the CLI flag's priority."""
    monkeypatch.setenv("LOG_LEVEL", level)

    with caplog.at_level(logging.DEBUG):
        result = runner.invoke(app, [*flags, "employees", "3"])

    assert result.exit_code == 1
    assert "Set DATABASE_URL" in result.stderr
    assert logging.getLogger("tnsr_org").level == expected_level
    diagnostic_logged = "Looking up office employees" in caplog.text
    assert diagnostic_logged == (expected_level == logging.DEBUG)


def test_employees_prints_one_line_per_employee() -> None:
    """Replace line breaks within a name with spaces."""
    service: Mock = create_autospec(
        OfficeStaffService, instance=True, spec_set=True
    )
    service.list_office_employees.return_value = [
        Employee(7, "Анна\r\nПетрова\u2028Младшая"),
        Employee(8, "Борис Сидоров"),
    ]
    container = AppContainer(service=service, source=JsonDataSource)

    result = runner.invoke(app, ["employees", "7"], obj=container)

    assert result.exit_code == 0
    assert result.stdout == "Анна Петрова Младшая\nБорис Сидоров\n"
    service.list_office_employees.assert_called_once_with(7)
