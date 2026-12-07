import logging
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, cast

import typer

from tnsr_org.application.errors import ConfigurationError, StorageError
from tnsr_org.bootstrap import AppContainer, build_container
from tnsr_org.config import resolve_log_level
from tnsr_org.domain.errors import (
    EmployeeNotFoundError,
    InvalidEmployeeIdError,
    SnapshotError,
)
from tnsr_org.domain.validation import NODE_ID_RANGE
from tnsr_org.logging_config import setup_logging

app = typer.Typer(
    help="Import organization data and list employees in the same office.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,
)
logger = logging.getLogger(__name__)


@contextmanager
def _command_context(ctx: typer.Context) -> Iterator[AppContainer]:
    """Configure command logging and dependencies, and handle known errors."""
    try:
        verbose = bool(ctx.meta.get("verbose", False))
        setup_logging(resolve_log_level(verbose=verbose))
        if ctx.obj is None:
            ctx.obj = build_container()
        yield cast(AppContainer, ctx.obj)
    except (
        ConfigurationError,
        SnapshotError,
        EmployeeNotFoundError,
        InvalidEmployeeIdError,
        StorageError,
    ) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(1) from error


def _show_version(value: bool) -> None:
    """Print the installed package version."""
    if value:
        typer.echo(version("tnsr-org-cli"))
        raise typer.Exit()


@app.callback()
def configure(
    ctx: typer.Context,
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Show debug logs.")
    ] = False,
    show_version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_show_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Store options for this CLI invocation."""
    ctx.meta["verbose"] = verbose


@app.command("import")
def import_file(
    ctx: typer.Context,
    path: Annotated[
        Path, typer.Argument(metavar="FILE", help="JSON snapshot.")
    ],
) -> None:
    """Apply a complete organization snapshot from JSON."""
    with _command_context(ctx) as dependencies:
        logger.debug("Reading and validating snapshot")
        result = dependencies.service.import_snapshot(
            dependencies.source(path)
        )
    typer.echo(
        f"Added: {result.added}, updated: {result.updated}, "
        f"deleted: {result.deleted}"
    )


# Pass negative IDs to the service's range check.
@app.command(context_settings={"ignore_unknown_options": True})
def employees(
    ctx: typer.Context,
    employee_id: Annotated[
        int,
        typer.Argument(metavar="ID", help=f"Employee ID {NODE_ID_RANGE}."),
    ],
) -> None:
    """Print office employee names in ID order."""
    with _command_context(ctx) as dependencies:
        logger.debug("Looking up office employees")
        records = dependencies.service.list_office_employees(employee_id)
    for record in records:
        typer.echo(" ".join(record.name.splitlines()))
