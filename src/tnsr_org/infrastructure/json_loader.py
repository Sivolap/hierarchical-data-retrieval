import json
from pathlib import Path
from typing import Never

from tnsr_org.application.interfaces import DataSource
from tnsr_org.domain.errors import SnapshotError
from tnsr_org.domain.models import NodeType, OrgNode
from tnsr_org.domain.validation import NODE_ID_RANGE, is_node_id


class JsonDataSource(DataSource):
    """Read organization nodes from a JSON file."""

    def __init__(self, path: Path) -> None:
        """Store the path to the snapshot for later reading."""
        self._path = path

    def load_nodes(self) -> list[OrgNode]:
        """Read UTF-8 JSON and validate the format of each record."""
        path = self._path
        try:
            with path.open(encoding="utf-8") as file:
                records: object = json.load(
                    file, parse_constant=_reject_constant
                )
        except (OSError, UnicodeDecodeError) as error:
            raise SnapshotError(
                f"Could not read {path} as UTF-8: {error}"
            ) from error
        except (ValueError, RecursionError) as error:
            raise SnapshotError(
                f"Could not parse JSON in {path}: {error}"
            ) from error

        if not isinstance(records, list):
            raise SnapshotError("The top-level JSON value must be an array")

        nodes: list[OrgNode] = []
        for position, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                raise SnapshotError(f"Record {position}: expected an object")
            nodes.append(_parse_node(record, position))
        return nodes


def _reject_constant(value: str) -> Never:
    """Reject nonstandard constants accepted by json.load."""
    raise ValueError(f"{value} is not valid JSON")


def _parse_node(record: dict[str, object], position: int) -> OrgNode:
    """Convert one record into a typed node."""
    location = f"Record {position}"
    try:
        raw_id = record["id"]
        raw_parent = record["ParentId"]
        name = record["Name"]
        raw_type = record["Type"]
    except KeyError as error:
        raise SnapshotError(
            f"{location}: missing field {error.args[0]}"
        ) from error

    node_id = _parse_id(raw_id, f"{location}, field id")
    parent_id = (
        None
        if raw_parent is None
        else _parse_id(raw_parent, f"{location}, field ParentId")
    )
    if not isinstance(name, str):
        raise SnapshotError(f"{location}, field Name: expected a string")
    if "\x00" in name:
        raise SnapshotError(
            f"{location}, field Name: NUL characters are not allowed"
        )
    try:
        name.encode("utf-8")
    except UnicodeEncodeError as error:
        raise SnapshotError(
            f"{location}, field Name: invalid Unicode character"
        ) from error

    if type(raw_type) is not int:
        raise SnapshotError(f"{location}, field Type: expected an integer")
    try:
        node_type = NodeType(raw_type)
    except ValueError as error:
        raise SnapshotError(
            f"{location}, field Type: expected 1, 2, or 3"
        ) from error

    return OrgNode(
        id=node_id, parent_id=parent_id, name=name, node_type=node_type
    )


def _parse_id(value: object, location: str) -> int:
    """Validate an ID and identify its field in the error message."""
    if not is_node_id(value):
        raise SnapshotError(f"{location}: expected an integer {NODE_ID_RANGE}")
    return value
