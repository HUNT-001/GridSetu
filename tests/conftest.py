"""Shared fixtures: the stress week is simulated once per test session."""
import pytest

from gridsetu.config import load_scenario
from gridsetu.simulate import run_week


@pytest.fixture(scope="session")
def week():
    return run_week(load_scenario(), "stress week", cloudy_days=[2, 4], verbose=False)
