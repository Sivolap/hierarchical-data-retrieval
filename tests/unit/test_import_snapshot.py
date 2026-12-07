import json
from pathlib import Path
from typing import cast
from unittest.mock import Mock, create_autospec

import pytest

from tnsr_org.application.interfaces import DataSource, UnitOfWork
from tnsr_org.application.services import OfficeStaffService
from tnsr_org.domain.errors import SnapshotError
from tnsr_org.domain.models import NodeType, OrgNode
from tnsr_org.domain.validation import validate_snapshot
from tnsr_org.infrastructure.json_loader import JsonDataSource

OFFICE = {"id": 1, "ParentId": None, "Name": "Офис", "Type": 1}
DEPARTMENT = {"id": 2, "ParentId": 1, "Name": "Отдел", "Type": 2}
EMPLOYEE = {"id": 3, "ParentId": 2, "Name": "Иванов", "Type": 3}


@pytest.fixture
def unit_of_work() -> Mock:
    """Provide a mock that records attempts to open a transaction."""
    uow_mock: Mock = create_autospec(UnitOfWork, instance=True, spec_set=True)
    return uow_mock


@pytest.fixture
def service(unit_of_work: Mock) -> OfficeStaffService:
    """Create the application service without a database connection."""
    return OfficeStaffService(unit_of_work)


def test_unknown_node_type_does_not_open_transaction(
    service: OfficeStaffService, unit_of_work: Mock
) -> None:
    """Reject an unsupported node type even under a department."""
    source: Mock = create_autospec(DataSource, instance=True, spec_set=True)
    source.load_nodes.return_value = (
        OrgNode(1, None, "Офис", NodeType.OFFICE),
        OrgNode(2, 1, "Отдел", NodeType.DEPARTMENT),
        OrgNode(3, 2, "Узел", cast(NodeType, 4)),
    )

    with pytest.raises(
        SnapshotError, match="Unsupported node type 4 for node 3"
    ):
        service.import_snapshot(source)

    unit_of_work.transaction.assert_not_called()


@pytest.mark.parametrize(
    ("records", "message"),
    [
        ([OFFICE | {"id": 0}], "field id: expected an integer from 1 to"),
        ([OFFICE, OFFICE], "Duplicate ID 1"),
        ([OFFICE, DEPARTMENT | {"Name": " \t\n"}], "Node 2 has an empty name"),
        (
            [OFFICE, DEPARTMENT | {"ParentId": 99}],
            "unknown parent ID 99",
        ),
        (
            [OFFICE, DEPARTMENT | {"ParentId": -1}],
            "field ParentId: expected an integer from 1 to",
        ),
        ([OFFICE, DEPARTMENT | {"ParentId": 2}], "references itself"),
        ([OFFICE | {"ParentId": 2}, DEPARTMENT], "ParentId must be null"),
        ([OFFICE, DEPARTMENT | {"ParentId": None}], "requires a ParentId"),
        (
            [
                OFFICE,
                DEPARTMENT,
                EMPLOYEE,
                DEPARTMENT | {"id": 4, "ParentId": 3},
            ],
            "The parent of department 4 must be an office "
            "or another department",
        ),
        (
            [OFFICE, EMPLOYEE | {"ParentId": 1}],
            "The parent of employee 3 must be a department",
        ),
        (
            [
                OFFICE,
                DEPARTMENT,
                EMPLOYEE,
                DEPARTMENT | {"id": 4, "ParentId": 5},
                DEPARTMENT | {"id": 5, "ParentId": 6},
                DEPARTMENT | {"id": 6, "ParentId": 4},
            ],
            "Cycle in parent chain: 4 -> 5 -> 6 -> 4",
        ),
    ],
)
def test_invalid_hierarchy_does_not_open_transaction(
    tmp_path: Path,
    service: OfficeStaffService,
    unit_of_work: Mock,
    records: object,
    message: str,
) -> None:
    """Reject an invalid hierarchy before accessing storage."""
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(records), encoding="utf-8")

    with pytest.raises(SnapshotError, match=message):
        service.import_snapshot(JsonDataSource(path))

    unit_of_work.transaction.assert_not_called()


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b"[{", "Could not parse JSON"),
        (b"\xff", "as UTF-8"),
        (b'{"id": 1}', "must be an array"),
        (b'[{"Id": 1}]', "missing field id"),
        (
            json.dumps([OFFICE | {"id": True}], ensure_ascii=False).encode(),
            "field id: expected an integer",
        ),
        (
            b'[{"id": 2147483648, "ParentId": null, "Name": "", "Type": 1}]',
            "field id: expected an integer from 1 to",
        ),
    ],
)
def test_invalid_input_does_not_open_transaction(
    tmp_path: Path,
    service: OfficeStaffService,
    unit_of_work: Mock,
    payload: bytes,
    message: str,
) -> None:
    """Reject invalid input before opening a transaction."""
    path = tmp_path / "snapshot.json"
    path.write_bytes(payload)

    with pytest.raises(SnapshotError, match=message):
        service.import_snapshot(JsonDataSource(path))

    unit_of_work.transaction.assert_not_called()


def test_accepts_multiline_employee_name() -> None:
    """Accept an employee name with a line break and preserve it."""
    name = "Анна\nПетрова"
    nodes = (
        OrgNode(1, None, "Офис", NodeType.OFFICE),
        OrgNode(2, 1, "Отдел", NodeType.DEPARTMENT),
        OrgNode(3, 2, name, NodeType.EMPLOYEE),
    )

    assert validate_snapshot(nodes)[3].name == name
