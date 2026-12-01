"""Battery-only variant, alternatives, home inverters, targeted plugs and value of lost load."""
import numpy as np
import pytest

from gridsetu import alternatives as alt
from gridsetu.economics import annual
from gridsetu.simulate import stress_and_representative


@pytest.fixture(scope="module")
def weeks():
    return stress_and_representative(None, {"simulation": {"seed": 42}}, verbose=False)


@pytest.fixture(scope="module")
def sim(weeks):
    with pytest.MonkeyPatch.context() as mp:      # reuse the simulated weeks instead of running them again
        mp.setattr(alt, "stress_and_representative", lambda *a, **k: weeks)
        return alt.simulate(seeds=1)


def test_battery_only_has_no_software(weeks):
    for wk in ("stress", "representative"):
        m = weeks[wk].feeder["battery_only"].metrics
        assert m["tier3_curtailed_kwh"] == 0 and m["tier2_curtailed_kwh"] == 0
        assert m["lifeline_home_hours"] == 0
        assert m["battery_discharge_kwh"] > 0


def test_battery_only_cannot_answer_the_discom(weeks):
    # no comms: wherever the DISCOM's rotation switched the baseline off, it switches battery_only off too
    for wk in ("stress", "representative"):
        base = weeks[wk].feeder["baseline"].ts["state"].astype(str)
        bo = weeks[wk].feeder["battery_only"].ts["state"].astype(str)
        rot = (base == "rotation_trip").to_numpy()
        assert bo[rot].str.contains("trip").all()


def test_battery_only_islands_critical_loads_and_sits_between(weeks):
    w = weeks["stress"].feeder
    assert w["battery_only"].metrics["critical_outage_hours"] <= w["baseline"].metrics["critical_outage_hours"]
    assert w["battery_only"].metrics["overload_trips"] <= w["baseline"].metrics["overload_trips"]
    assert (w["gridsetu"].metrics["saidi_h"] <= w["battery_only"].metrics["saidi_h"]
            <= w["baseline"].metrics["saidi_h"])


def test_inverter_covers_lights_and_fans_until_empty_then_recharges():
    inv = {"usable_kwh": 0.9, "backup_load_kw": 0.25, "recharge_kw": 0.13}
    dt = 0.25
    status = np.zeros((40, 2), np.uint8)
    status[:20, :] = 2                       # 5 h outage for both homes
    load = np.ones((2, 40))
    owners = np.array([True, False])
    st, served = alt.apply_inverters(status, load, owners, inv, dt)
    covered = int(0.9 / (0.25 * dt) + 1e-9)  # 14 steps of 0.0625 kWh
    assert (st[:covered, 0] == 3).all() and (st[covered:20, 0] == 2).all()
    assert (st[:20, 1] == 2).all()           # no inverter, no help
    assert served == pytest.approx(covered * 0.25 * dt)
    assert (st[20:, 0] == 0).all()           # supply back: recharging, supplied


def test_unserved_by_class_adds_up(weeks):
    w = weeks["stress"]
    for v in ("baseline", "gridsetu"):
        r = w.feeder[v]
        c = alt.class_unserved(r, w.feeder_loads, w.sc.feeder["shiftable_share_tier3"], w.sc.dt_h)
        assert sum(c.values()) == pytest.approx(r.metrics["total_unserved_kwh"], rel=1e-6)


def test_gridsetu_row_matches_the_business_case(sim):
    res = alt.build(sim)
    hv, a_h = alt.headline_variant(sim)
    assert hv == "gridsetu_targeted_plugs"                 # the headline uses targeted plugs
    yr = annual(alt._pair(sim["per_seed"], hv), a_h)
    row = res["alternatives"]["gridsetu"]
    assert row["annual_cost_inr"] == yr["total_cost_inr_per_year"]
    assert row["cost_per_avoided_home_outage_hour_inr"] == yr["cost_per_avoided_home_outage_hour_inr"]
    # the all-homes sensitivity row is the targeted-plugs block's all-homes side
    allh = res["targeted_smart_plugs"]["all_homes"]
    assert res["alternatives"]["gridsetu_all_homes_plugs"]["annual_cost_inr"] == allh["total_cost_inr_per_year"]
    assert row["annual_cost_inr"] == res["targeted_smart_plugs"]["targeted"]["total_cost_inr_per_year"]


def test_alternatives_tell_one_story(sim):
    rows = alt.build(sim)["alternatives"]
    m = {k: r["monthly"] for k, r in rows.items()}
    # an upgrade has no battery: it cannot island the clinic, school or pump
    for L in ("D", "E"):
        assert m[f"upgrade_{L}"]["overload_trips"] == 0
        assert m[f"upgrade_{L}"]["critical_outage_hours"] > 0
        assert rows[f"upgrade_{L}"]["status"] == "PENDING_SOURCE"       # no sourced transformer price yet
    # inverters help homes, more of them help more, and never the critical loads
    s = [m[f"home_inverters_{p}pct"]["saidi_h"] for p in (10, 30, 50)]
    assert m["baseline"]["saidi_h"] > s[0] > s[1] > s[2]
    assert all(m[f"home_inverters_{p}pct"]["critical_outage_hours"] == m["baseline"]["critical_outage_hours"]
               for p in (10, 30, 50))


def test_targeted_plugs_cost_less_per_home(sim):
    tp = alt.build(sim)["targeted_smart_plugs"]
    assert 0 < tp["homes_with_plug_share"] < 1
    assert tp["targeted"]["cost_per_home_per_month_inr"] < tp["all_homes"]["cost_per_home_per_month_inr"]


def test_voll_skips_unsourced_classes(sim):
    vl = alt.build(sim)["value_of_lost_load"]
    for c, x in vl["by_class"].items():
        assert (x["voll_inr_per_kwh"] is None) == (x["value_inr_per_year"] is None)
    assert vl["valued_classes_inr_per_year"] == sum(x["value_inr_per_year"] or 0 for x in vl["by_class"].values())


def test_stress_frequency_keeps_the_headline(sim):
    sf = alt.stress_frequency(sim)
    ns = [c["stress_weeks_per_year"] for c in sf["cases"]]
    assert ns[0] == sf["about"]["headline_stress_weeks"] == 13
    hv, a_h = alt.headline_variant(sim)
    yr = annual(alt._pair(sim["per_seed"], hv), a_h)
    assert sf["cases"][0]["breakeven_value_inr_per_kwh"] == yr["breakeven_value_inr_per_kwh"]
