from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tnsr_org.application.interfaces import DataSource
from tnsr_org.application.services import OfficeStaffService
from tnsr_org.config import AppConfig
from tnsr_org.infrastructure.database import PostgresSession
from tnsr_org.infrastructure.json_loader import JsonDataSource
from tnsr_org.infrastructure.uow import PostgresUnitOfWork


@dataclass(frozen=True, slots=True)
class AppContainer:
    """Dependencies used by the CLI commands."""

    service: OfficeStaffService
    source: Callable[[Path], DataSource]


def build_container() -> AppContainer:
    """Wire the application with an on-demand PostgreSQL connection."""
    session = PostgresSession.from_dsn(
        lambda: AppConfig.from_env().database_url
    )
    return AppContainer(
        service=OfficeStaffService(PostgresUnitOfWork(session)),
        source=JsonDataSource,
    )
