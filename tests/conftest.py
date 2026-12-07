import json
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def example_path() -> Path:
    """Return the path to the shared organization example."""
    return Path(__file__).resolve().parents[1] / "data/organization.json"


@pytest.fixture
def example_records(example_path: Path) -> list[dict[str, object]]:
    """Load a fresh set of records that each test can modify."""
    records: list[dict[str, object]] = json.loads(
        example_path.read_text(encoding="utf-8")
    )
    return records
