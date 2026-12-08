from collections.abc import Iterator
from contextlib import contextmanager

from tnsr_org.application.interfaces import OrgRepository, UnitOfWork
from tnsr_org.infrastructure.database import PostgresSession
from tnsr_org.infrastructure.postgres import PostgresOrgRepository


class PostgresUnitOfWork(UnitOfWork):
    """Bind the repository to a connection for one transaction."""

    def __init__(self, session: PostgresSession) -> None:
        """Accept the session that manages PostgreSQL transactions."""
        self._session = session

    @contextmanager
    def transaction(self) -> Iterator[OrgRepository]:
        """Yield a repository for one PostgreSQL transaction."""
        with self._session.transaction() as conn:
            yield PostgresOrgRepository(conn)
