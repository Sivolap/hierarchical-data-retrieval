from abc import abstractmethod
from collections.abc import Iterable, Mapping
from contextlib import AbstractContextManager
from typing import Protocol

from tnsr_org.domain.models import Employee, ImportResult, OrgNode


class DataSource(Protocol):
    """Source of nodes for a complete snapshot."""

    @abstractmethod
    def load_nodes(self) -> Iterable[OrgNode]:
        """Load nodes and validate the format of each record."""
        ...


class OrgRepository(Protocol):
    """Contract for synchronizing snapshots and looking up employees."""

    @abstractmethod
    def sync_snapshot(self, nodes: Mapping[int, OrgNode]) -> ImportResult:
        """Apply a validated snapshot in the current transaction."""
        ...

    @abstractmethod
    def list_office_employees(self, employee_id: int) -> list[Employee]:
        """Return office employees in ID order or an empty list."""
        ...


class UnitOfWork(Protocol):
    """Bind the repository to a transaction for one operation."""

    @abstractmethod
    def transaction(self) -> AbstractContextManager[OrgRepository]:
        """Yield a repository, end the transaction, and propagate errors."""
        ...
