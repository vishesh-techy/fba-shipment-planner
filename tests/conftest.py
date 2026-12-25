import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fba_planner.config import load_config  # noqa: E402
from fba_planner.data import Sku, load_data  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def data():
    return load_data()


@pytest.fixture
def sku():
    """A small, light, healthy-margin product on the India lane."""
    return Sku(sku="TEST-1", name="Test product", lane="IN-US", price=25.0, unit_cost=6.0, amazon_fees=9.0,
               weight_kg=0.4, length_cm=20, width_cm=15, height_cm=8, carton_qty=20)
