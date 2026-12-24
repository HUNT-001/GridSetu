"""Battery sizing: cost scaling, and that the design size reproduces the full-year feeder."""
import json

import pytest

from gridsetu import batterysize as B
from gridsetu.realdata import ROOT


def test_design_size_costs_what_the_business_case_says():
    econ = json.loads((ROOT / "outputs" / "economics" / "economics.json").read_text(encoding="utf-8"))["annual"]
    assert B.annual_cost(200)["total"] == pytest.approx(econ["total_cost_inr_per_year"], abs=2)
    assert B.annual_cost(100)["battery"] * 2 == pytest.approx(B.annual_cost(200)["battery"], abs=2)


def test_summary_adds_weeks_and_averages_seeds():
    def row(seed, week, dark):
        base = {k: 0.0 for k in B.KEYS}
        gs = {**base, "dark_home_hours": dark, "paused_h_worst_home": week, "paused_home_hours": 1.0, "call_capacity_kw": 100.0}
        return {"seed": seed, "week": week, "sizes": {"none": {**base, "dark_home_hours": 100.0}, **{n: dict(gs) for n in B.SIZES}}}
    s = B.summarise([row(0, 0, 10), row(0, 1, 20), row(1, 0, 30), row(1, 1, 40)])
    assert s["200"]["dark_home_hours"] == {"mean": 50.0, "min": 30.0, "max": 70.0}
    assert s["200"]["paused_h_worst_home_week"]["max"] == 1 and s["200"]["call_capacity_kw"]["mean"] == 100
    assert s["200_aged"]["cost"] == s["200"]["cost"]                      # an aged pack was bought new
