import logging
import os
from dataclasses import dataclass
from typing import Self

from tnsr_org.application.errors import (
    ConfigurationError,
    DatabaseConfigurationError,
)


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Database connection settings."""

    database_url: str

    @classmethod
    def from_env(cls) -> Self:
        """Read the connection string from the environment."""
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            raise DatabaseConfigurationError("Set DATABASE_URL for PostgreSQL")
        return cls(database_url=database_url)


def resolve_log_level(*, verbose: bool = False) -> int:
    """Resolve the log level from the CLI flag or LOG_LEVEL."""
    if verbose:
        return logging.DEBUG

    level = os.environ.get("LOG_LEVEL", "WARNING").strip().upper()
    levels = logging.getLevelNamesMapping()
    if level not in levels:
        valid = ", ".join(sorted(levels))
        raise ConfigurationError(f"Invalid LOG_LEVEL. Allowed values: {valid}")
    return levels[level]
