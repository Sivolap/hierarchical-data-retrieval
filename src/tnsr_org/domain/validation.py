from collections.abc import Iterable, Mapping
from typing import TypeGuard

from tnsr_org.domain.errors import SnapshotError
from tnsr_org.domain.models import NodeType, OrgNode

MIN_NODE_ID = 1
MAX_NODE_ID = 2**31 - 1
NODE_ID_RANGE = f"from {MIN_NODE_ID} to {MAX_NODE_ID}"


def is_node_id(value: object) -> TypeGuard[int]:
    """Check whether the value is a valid integer node ID."""
    return type(value) is int and MIN_NODE_ID <= value <= MAX_NODE_ID


def validate_snapshot(nodes: Iterable[OrgNode]) -> dict[int, OrgNode]:
    """Validate a snapshot and index its nodes by ID in any input order."""
    by_id: dict[int, OrgNode] = {}
    for node in nodes:
        if node.id in by_id:
            raise SnapshotError(f"Duplicate ID {node.id} in snapshot")
        _validate_node_fields(node)
        by_id[node.id] = node

    if not by_id:
        raise SnapshotError(
            "Snapshot is empty. At least one record is required"
        )

    for node in by_id.values():
        _validate_parent(node, by_id)

    _check_cycles(by_id)
    return by_id


def _validate_node_fields(node: OrgNode) -> None:
    """Validate the IDs and name of a single node."""
    if not is_node_id(node.id):
        raise SnapshotError(f"Node ID must be an integer {NODE_ID_RANGE}")
    if node.parent_id is not None and not is_node_id(node.parent_id):
        raise SnapshotError(
            f"ParentId of node {node.id} must be an integer {NODE_ID_RANGE}"
        )

    if not node.name.strip():
        raise SnapshotError(f"Node {node.id} has an empty name")


def _validate_parent(node: OrgNode, nodes: Mapping[int, OrgNode]) -> None:
    """Check that the node's parent exists and has an allowed type."""
    parent_id = node.parent_id
    if parent_id == node.id:
        raise SnapshotError(f"Node {node.id} references itself")

    if node.node_type is NodeType.OFFICE:
        if parent_id is not None:
            raise SnapshotError(f"Office {node.id}: ParentId must be null")
        return

    if parent_id is None:
        raise SnapshotError(f"Node {node.id} requires a ParentId")

    parent = nodes.get(parent_id)
    if parent is None:
        raise SnapshotError(
            f"Node {node.id} references unknown parent ID {parent_id}"
        )

    match node.node_type:
        case NodeType.DEPARTMENT:
            if parent.node_type not in (NodeType.OFFICE, NodeType.DEPARTMENT):
                raise SnapshotError(
                    f"The parent of department {node.id} must be an office "
                    f"or another department. Check ParentId {parent_id}"
                )
        case NodeType.EMPLOYEE:
            if parent.node_type is not NodeType.DEPARTMENT:
                raise SnapshotError(
                    f"The parent of employee {node.id} must be a department. "
                    f"Check ParentId {parent_id}"
                )
        case _:
            raise SnapshotError(
                f"Unsupported node type {node.node_type} for node {node.id}"
            )


def _check_cycles(nodes: Mapping[int, OrgNode]) -> None:
    """Detect cycles in parent chains and skip already checked nodes."""
    checked: set[int] = set()
    for node_id in nodes:
        path: dict[int, int] = {}
        current: int | None = node_id
        while current is not None and current not in checked:
            if current in path:
                cycle = list(path)[path[current] :] + [current]
                chain = " -> ".join(map(str, cycle))
                raise SnapshotError(f"Cycle in parent chain: {chain}")
            path[current] = len(path)
            current = nodes[current].parent_id
        checked.update(path)
