"""The control room's advice may use only what is known the day before, and its published score must add up."""
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from gridsetu.advice import ACT_RISK, WATCH_RISK, feeder_day, pilot_voltage_limit_kw, score, trip_risk
from gridsetu.config import load_scenario
from gridsetu.fleet import define_fleet

OUT = Path(__file__).resolve().parents[1] / "outputs"
IDX = pd.date_range("2026-09-14", periods=96, freq="15min")


@pytest.fixture(scope="module")
def pilot():
    sc = load_scenario()
    return sc.feeder, next(f for f in define_fleet(sc) if f.is_pilot)


def _fc(peak, spread=0.05):
    h = np.arange(96) / 4
    x = 120 + (peak - 120) * np.exp(-((h - 19) / 1.5) ** 2)
    return {"q10": x * (1 - spread), "q50": x, "q90": x * (1 + spread)}


def test_a_quiet_day_gives_no_advice(pilot):
    cfg, ff = pilot
    a = feeder_day(ff, IDX, _fc(200), np.zeros(96), cfg, 90)
    assert a["level"] == "ok" and not (a["why"] or a["without"] or a["with"] or a["tags"])


def test_an_overload_day_names_the_evening_window(pilot):
    cfg, ff = pilot
    a = feeder_day(ff, IDX, _fc(340), np.zeros(96), cfg, 90)
    assert a["level"] == "act" and {"overload", "voltage"} <= set(a["tags"])
    assert "on a 300 kW transformer, worst from 18:15 to 20:00" in a["why"][0]
    assert a["trip_risk_pct"] >= 100 * ACT_RISK


def test_risk_rises_with_demand(pilot):
    cfg, ff = pilot
    r = [trip_risk(ff, _fc(p), cfg) for p in (250, 300, 320, 340, 360)]
    assert r == sorted(r) and r[0] == 0 and r[-1] < 1


def test_the_promise_never_exceeds_the_ask_or_the_offer(pilot):
    cfg, ff = pilot
    shed = np.where((np.arange(96) >= 70) & (np.arange(96) < 80), 0.1, 0.0)
    a = feeder_day(ff, IDX, _fc(200), shed, cfg, 90)
    assert a["level"] == "act" and a["tags"] == ["shortage"]
    assert "20 of the 20 kW" in a["with"][-1]
    assert "from 17:30 to 20:00" in a["why"][0]


def test_voltage_is_only_claimed_for_the_pilot(pilot):
    cfg, ff = pilot
    other = copy.copy(ff)
    other.is_pilot = False
    assert "voltage" not in feeder_day(other, IDX, _fc(340), np.zeros(96), cfg, 90)["tags"]
    assert 280 < pilot_voltage_limit_kw() < 300


def test_score_counts():
    s = score([(0.5, True, False), (0.5, False, False), (0.2, True, True), (0.0, False, False)], [(True, True), (False, True), (True, False)])
    assert s["trip_days"] == 2 and s["caught_pct"] == 100.0
    assert (s["shortage_days"], s["shortage_days_warned"], s["shortage_false_alarms"]) == (2, 1, 1)


def test_published_score_is_consistent():
    d = json.loads((OUT / "advice" / "advice.json").read_text(encoding="utf-8"))
    s, a = d["score"], d["about"]
    assert not set(a["seeds"]) & {42, 142, 242}          # scored on weeks the levels were not chosen on
    assert (a["act_risk"], a["watch_risk"]) == (ACT_RISK, WATCH_RISK)
    assert sum(b["feeder_days"] for b in s["levels"]) == s["feeder_days"] == 20 * 14 * len(a["seeds"])
    assert sum(b["tripped"] for b in s["levels"]) == s["trip_days"]
    pct = [b["tripped_pct"] for b in s["levels"]]
    assert pct == sorted(pct, reverse=True)
