"""Sharing ledger on toy data; futures helper arithmetic."""
import numpy as np

from gridsetu.futures import second_life
from gridsetu.p2p import ledger


def test_ledger_conserves_energy_and_shares_before_storing():
    T = 8
    hh = np.full((10, T), 0.5)                      # 10 homes, 0.5 kW each
    pv = np.zeros(T); pv[2:6] = 12.0                # 12 kW midday from 4 solar homes
    r = ledger(hh, np.zeros(T), pv, 4)
    parts = (r["used_at_home_pct"] + r["shared_with_neighbours_pct"] + r["stored_in_community_battery_pct"]
             + r["exported_pct"] + r["beyond_export_limit_pct"])
    assert abs(parts - 100) < 0.2
    # surplus 4 x (3 - 0.5) = 10 kW; neighbours need 6 x 0.5 = 3 kW -> 3 shared, 7 to the battery
    assert r["shared_with_neighbours_pct"] > 0 and r["stored_in_community_battery_pct"] > 0
    assert r["exported_pct"] == 0


def test_second_life_breakeven_is_consistent():
    econ = {"annual": {"costs_inr_per_year": {"battery": 100.0}}}
    s = second_life(econ)
    assert abs(s["breakeven_price_vs_new_at_assumed_life"] / 0.75 * 10 / 5 - 1) < 1e-9
    assert s["cost_vs_new"] > 1
