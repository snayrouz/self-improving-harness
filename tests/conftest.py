from pathlib import Path

import pytest

from runtime.agent import load_harness

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def seed_harness():
    return load_harness(REPO_ROOT / "harness")
