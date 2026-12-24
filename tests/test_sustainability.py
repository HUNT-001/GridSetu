"""Sustainability accounting: arithmetic on hand-made energy flows (no simulation)."""
import pytest

from gridsetu import sustainability as S


def _sims(imports):
    base = {"import_kwh": 1000.0, "unserved_kwh": 100.0, "solar_used_kwh": 50.0, "solar_available_kwh": 50.0,
            "critical_outage_h": 5.0, "saidi_h": 5.0, "pump_lost_kwh": 10.0}
    good = {**base, "unserved_kwh": 0.0, "critical_outage_h": 0.0, "saidi_h": 0.0, "pump_lost_kwh": 0.0}
    return {k: {"baseline": dict(base), "gridsetu": {**good, "import_kwh": i}} for k, i in imports.items()}


def test_battery_manufacture_and_losses_are_charged_to_gridsetu():
    r = S.evaluate(_sims({60: 1108.0, 110: 900.0, 160: 700.0}))
    making = 117.7 * 200 / 10 / 13
    c = r["cases"]["gridsetu_60"]
    assert c["kg_co2_per_kwh_avoided"]["grid_average"] == pytest.approx((108 * 0.675 + making) / 100, abs=1e-3)
    assert c["change_t_co2_year"]["grid_average"] > 0                      # more service means more energy


def test_carbon_neutral_solar_needs_more_than_energy_neutral():
    r = S.evaluate(_sims({60: 1500.0, 110: 900.0, 160: 100.0}))
    assert 60 < r["energy_neutral_community_solar_kwp"] < r["carbon_neutral_community_solar_kwp"] < 160


def test_solar_alone_is_reported_so_its_effect_is_not_credited_to_gridsetu():
    r = S.evaluate(_sims({60: 1100.0, 110: 900.0, 160: 700.0}))
    assert "baseline_110" in r["cases"] and "kg_co2_per_kwh_avoided" not in r["cases"]["baseline_110"]
