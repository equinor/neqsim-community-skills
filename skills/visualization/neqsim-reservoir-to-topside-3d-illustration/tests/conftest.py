import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "examples" / "data"


@pytest.fixture
def spec():
    """The example system. Every test gets its own copy to change."""
    return json.loads((DATA / "gas_condensate_system.json").read_text(encoding="utf-8"))


@pytest.fixture
def document():
    """The stored NeqSim results. Every test gets its own copy to change."""
    return json.loads(
        (DATA / "gas_condensate_results.json").read_text(encoding="utf-8")
    )
