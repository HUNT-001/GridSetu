"""Candidate LV layouts (docs/TOPOLOGY.md, section 5): consistency with the LV study and basic physics."""
from pathlib import Path

import pandas as pd
import pytest

from gridsetu.lvlayouts import run_layouts

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def layouts(tmp_path_factory):
    return run_layouts(ROOT / "outputs" / "matlab", tmp_path_factory.mktemp("lv"))


def test_layout_a_with_actual_loads_matches_the_lv_study(layouts):
    # same network, same step, same solver: the snapshot must equal the 15-minute study at that step
    steps = pd.read_csv(ROOT / "outputs" / "lv" / "f07_stress_baseline_steps.csv", index_col=0)
    row = steps.loc[layouts["about"]["peak_step"]]
    a = layouts["layout_a_actual_loads"]
    assert a["min_voltage_pu"] == pytest.approx(row["v_min_pu"], abs=1e-4)
    assert a["transformer_loading_pu"] == pytest.approx(row["K"], abs=1e-4)


def test_shorter_circuits_and_more_transformers_behave_as_expected(layouts):
    ly = layouts["layouts"]
    assert all(ly[k]["min_voltage_pu"] > ly["A"]["min_voltage_pu"] for k in "BCDE")
    assert all(ly[k]["loss_pct_of_load"] < ly["A"]["loss_pct_of_load"] for k in "BCDE")
    assert ly["C"]["transformer_loading_pu"] > 1 > ly["D"]["transformer_loading_pu"] > ly["E"]["transformer_loading_pu"]
    # even spread is kinder than the real, uneven loads on the same layout
    assert ly["A"]["min_voltage_pu"] > layouts["layout_a_actual_loads"]["min_voltage_pu"]


def test_drop_budget_is_consistent(layouts):
    db = layouts["drop_budget"]
    assert db["max_length_m_for_110_kw"] == round(1000 * db["budget_kw_km"] / 110)
    assert db["today_over_budget_factor"] == pytest.approx(db["today_circuit_kw"] * 0.6 / db["budget_kw_km"], abs=0.01)
