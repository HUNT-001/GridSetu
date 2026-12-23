"""Full-year study: weather file handling, breakdown draws, and the market's view of repeated breakdowns."""
import numpy as np
import pandas as pd
import pytest

from gridsetu import fullyear as F
from gridsetu.config import load_scenario
from gridsetu.realdata import wind_cf_from_speed


def _reply(start, n, bad=()):
    idx = pd.date_range(start, periods=n, freq="1h").strftime("%Y%m%d%H")
    names = ("ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN", "T2M", "WS50M")
    p = {k: {t: float(i % 24) for i, t in enumerate(idx)} for k in names}
    for i in bad:
        p["T2M"][idx[i]] = -999.0
    return {"properties": {"parameter": p}}


def test_weather_table_joins_fills_short_gaps_and_refuses_long_ones():
    d = F.weather_table([_reply("2025-01-01", 48, bad=(5, 6)), _reply("2025-01-03", 24)])
    assert len(d) == 72 and d.attrs["filled_hours"] == 2
    assert d["temp_c"].iloc[5] == pytest.approx(5.0) and d["temp_c"].min() >= 0
    with pytest.raises(ValueError, match="gaps longer"):
        F.weather_table([_reply("2025-01-01", 48, bad=range(5, 12))])


def test_breakdowns_follow_the_published_rate_and_are_repeatable():
    t0 = pd.Timestamp(F.YEAR_START)
    t1 = t0 + pd.Timedelta(weeks=F.N_WEEKS)
    share = []
    for s in range(400):
        o = F.draw_breakdowns(0.0872, s)
        share.append(sum((min(pd.Timestamp(x["end"]), t1) - max(pd.Timestamp(x["start"]), t0)) / (t1 - t0) for x in o) / 2)
    assert np.mean(share) == pytest.approx(0.0872, abs=0.008)
    assert F.draw_breakdowns(0.0872, 3) == F.draw_breakdowns(0.0872, 3)
    assert F.draw_breakdowns(0.0, 3) == []


def test_in_week_keeps_only_overlapping_breakdowns():
    wk = pd.Timestamp("2026-03-02")
    o = [{"unit": "G1A", "start": "2026-02-20 00:00", "end": "2026-02-25 00:00"},
         {"unit": "G1A", "start": "2026-02-28 00:00", "end": "2026-03-03 00:00"},
         {"unit": "G1B", "start": "2026-03-08 23:00", "end": "2026-03-10 00:00"},
         {"unit": "G1B", "start": "2026-03-09 00:00", "end": "2026-03-10 00:00"}]
    assert F.in_week(o, wk) == o[1:3]


def test_day_ahead_market_is_surprised_by_every_new_breakdown(monkeypatch):
    """Second breakdown of the same unit in a week is a surprise too; one carried over from last week is known."""
    from gridsetu import market
    outs = [{"unit": "G1A", "start": "2026-09-10 00:00", "end": "2026-09-14 06:00"},     # carried over
            {"unit": "G1B", "start": "2026-09-15 10:00", "end": "2026-09-16 05:45"},
            {"unit": "G1B", "start": "2026-09-18 12:00", "end": "2026-09-18 20:00"}]
    sc = load_scenario(None, {"forced_outages": outs})
    seen = {}

    def fake(sc_, inp, steps, mode, sched, known):
        if mode == "DA":
            seen[int(steps[0]) // 96] = {g: known[g][steps].copy() for g in ("G1A", "G1B")}
        return {"gen": {"G1A": np.zeros(96), "G1B": np.zeros(96)}}
    monkeypatch.setattr(market, "_solve_day", fake)
    monkeypatch.setattr(market, "_collect", lambda *a: None)
    outage = {g: np.zeros(sc.n_steps, bool) for g in sc.generators}
    for o in outs:
        outage[o["unit"]][sc.step_of(o["start"]):sc.step_of(o["end"]) + 1] = True
    market.run_city(sc, type("I", (), {"outage": outage}))
    assert seen[0]["G1A"].sum() == 25                     # known until 06:00
    assert not seen[1]["G1B"].any()                       # new on day 2: a surprise
    assert seen[2]["G1B"].sum() == 24                     # its second day is known
    assert not seen[4]["G1B"].any()                       # broken again on day 5: a surprise


def test_wind_curve_limits():
    assert wind_cf_from_speed(np.array([0, 2.9, 12, 20, 25])).tolist() == pytest.approx([0, 0, 0.95, 0.95, 0])
