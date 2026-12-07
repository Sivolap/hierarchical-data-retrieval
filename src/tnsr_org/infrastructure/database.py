import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Self

import psycopg
from psycopg.rows import TupleRow

from tnsr_org.application.errors import (
    DatabaseConnectionError,
    SchemaNotInitializedError,
    StorageError,
)

logger = logging.getLogger(__name__)


class PostgresSession:
    """Manage a PostgreSQL connection and transaction for one operation."""

    def __init__(
        self, connect: Callable[[], psycopg.Connection[TupleRow]]
    ) -> None:
        """Accept a factory for connections that are outside a transaction."""
        self._connect = connect

    @classmethod
    def from_dsn(cls, get_dsn: Callable[[], str]) -> Self:
        """Create a session that reads the DSN when it connects."""

        def connect() -> psycopg.Connection[TupleRow]:
            """Read the connection settings and open a connection."""
            return psycopg.connect(get_dsn())

        return cls(connect)

    @contextmanager
    def transaction(self) -> Iterator[psycopg.Connection[TupleRow]]:
        """Set the isolation level and close the connection afterward."""
        try:
            with self._connect() as conn:
                conn.isolation_level = psycopg.IsolationLevel.READ_COMMITTED
                with conn.transaction():
                    yield conn
        except psycopg.Error as error:
            logger.debug(
                "PostgreSQL: %s, SQLSTATE %s",
                type(error).__name__,
                error.sqlstate,
            )
            if isinstance(
                error,
                (
                    psycopg.errors.UndefinedTable,
                    psycopg.errors.InvalidSchemaName,
                ),
            ):
                raise SchemaNotInitializedError(
                    "The organization schema is missing. "
                    "Apply 01-tnsr.sql to the selected database"
                ) from error
            if isinstance(error, psycopg.OperationalError):
                raise DatabaseConnectionError(
                    "Check PostgreSQL availability and DATABASE_URL"
                ) from error
            raise StorageError("The PostgreSQL operation failed") from error
