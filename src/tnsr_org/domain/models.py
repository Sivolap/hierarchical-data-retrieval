from dataclasses import dataclass
from enum import IntEnum


class NodeType(IntEnum):
    """Node type codes used in JSON and PostgreSQL."""

    OFFICE = 1
    DEPARTMENT = 2
    EMPLOYEE = 3


@dataclass(frozen=True, slots=True)
class OrgNode:
    """An office, department, or employee in a snapshot."""

    id: int
    parent_id: int | None
    name: str
    node_type: NodeType


@dataclass(frozen=True, slots=True)
class ImportResult:
    """Counts of rows added, updated, and deleted during an import."""

    added: int
    updated: int
    deleted: int


@dataclass(frozen=True, slots=True)
class Employee:
    """Employee record returned by an office lookup."""

    id: int
    name: str
