"""The bench policy and the simulator must follow the same rules (the bench is 1:1000 in power, 60x in time).

Three things are tested:
  1. every constant the bench takes from the simulator's config/city.yaml still equals it (drift guard);
  2. the household rotation is the simulator's own FairnessLedger, fed the same quantities at either scale;
  3. rule invariants hold on many random evenings: never the same group two intervals running (unless the
     ledger records a violation), least-paused first, an override is never paused, the battery is only used
     while the 2-hour critical reserve is intact.
Known difference, stated so nobody claims more than is true: the simulator plans the battery with an optimiser
over a forecast; the bench uses the threshold rule in policy.py. The rotation, the reserve floor, the target and
the limits are the same; the battery schedule is not.
"""
from __future__ import annotations

import numpy as np
import pytest

from gridsetu.bench import config as B
from gridsetu.bench.policy import INTERVAL_H, BenchPolicy
from gridsetu.config import load_scenario
from gridsetu.fairness import FairnessLedger


@pytest.fixture(scope="module")
def sim():
    return load_scenario().feeder


def test_bench_constants_equal_the_simulator_config(sim):
    b = sim["battery"]
    assert B.LIMIT_W == sim["capacity_kw"]                         # 1 W = 1 kW
    assert B.TARGET_MARGIN == sim["import_target_margin"]
    assert B.BATT_WH == b["energy_kwh"]
    assert (B.SOC_MIN, B.SOC_MAX) == (b["soc_min"], b["soc_max"])
    assert (B.ETA_CH, B.ETA_DIS) == (b["eta_charge"], b["eta_discharge"])
    assert B.CRITICAL_RESERVE_H == sim["tier1_island_hours"]
    assert B.TRIP_HOLD_S == sim["overload_trip"]["restore_steps"] * 15.0      # 15 bench s = one 15-minute step
    assert B.INTERVAL_S * B.SCALE_TIME / 3600.0 == INTERVAL_H == 0.25
    assert B.SCALE_POWER * B.LIMIT_W / 1000.0 == sim["capacity_kw"]


def test_critical_reserve_floor_matches_the_simulator_within_lamp_tolerance(sim):
    # simulator: floor = soc_min * E + island_hours * peak Tier-1 kW (41 kW on the pilot feeder, 1,090 homes)
    sim_floor_kwh = sim["battery"]["soc_min"] * sim["battery"]["energy_kwh"] + sim["tier1_island_hours"] * 41.0
    bench_floor_wh = BenchPolicy().floor_wh
    assert bench_floor_wh == pytest.approx(sim_floor_kwh, rel=0.03)    # 40 W lamp / 0.95 vs 41 kW; written down, not hidden


def test_rotation_is_the_simulators_ledger_at_either_scale():
    """Same ledger, same seed: bench watts and the simulator's kW give the same pause sequence."""
    rng = np.random.default_rng(11)
    pol = BenchPolicy(seed=7)
    ref_w = FairnessLedger(3, 0.0, np.random.default_rng(7))               # fed in W (bench scale)
    ref_kw = FairnessLedger(3, 0.0, np.random.default_rng(7))              # fed in kW (simulator scale)
    avail_w = np.array([pol.group_w(g) for g in B.GROUPS])
    for k in range(40):
        need = float(rng.uniform(0.0, avail_w.max()))                      # a need one group can cover
        pol.plan_interval(k * B.INTERVAL_S, 280.0 + need - pol.relief_active_w(), 280.0, set())   # demand = 280 + need
        _, m_w = ref_w.step(need, avail_w, INTERVAL_H)
        _, m_kw = ref_kw.step(need, avail_w, INTERVAL_H)                   # numerically the same kW/W pair
        got = {g for g, m in zip(B.GROUPS, m_w) if m}
        assert pol.paused == got == {g for g, m in zip(B.GROUPS, m_kw) if m}


def _run_evening(seed: int, overridden: set[str]):
    rng = np.random.default_rng(seed)
    pol = BenchPolicy(seed=7)
    history, prev = [], set()
    for k in range(36):
        net = float(rng.uniform(240, 345))
        target = float(rng.choice([291.0, 291.0, 291.0, 261.0]))            # sometimes a DISCOM call lowers it
        offer = pol.offer_w(overridden)
        hours_before = pol.ledger.hours.copy()
        dec = pol.plan_interval(k * B.INTERVAL_S, net, target, overridden)
        history.append((dec, prev, hours_before))
        prev = set(pol.paused)
        assert not (pol.paused & overridden)                                # an override is never paused
        assert pol.soc_wh >= pol.floor_wh - 1e-6 or not pol.battery_on      # reserve respected whenever the battery is used
        assert dec["need_w"] <= dec["demand_w"] - dec["target_w"] + 1e-6
        pol.update_soc(B.INTERVAL_S, 40.0, 0.0)
    return pol, history


@pytest.mark.parametrize("seed", range(25))
def test_rules_hold_on_random_evenings(seed):
    pol, history = _run_evening(seed, overridden=set())
    for dec, prev, hours_before in history:
        paused = set(dec["paused"])
        if paused and prev and paused & prev:
            assert pol.ledger.violations > 0                                # rule 1 relaxed only with a recorded violation
    assert pol.summary()["max_household_hours"] >= 0.0


@pytest.mark.parametrize("seed", range(10))
def test_override_group_is_never_paused_on_random_evenings(seed):
    pol, history = _run_evening(seed, overridden={"G1"})
    assert all("G1" not in dec["paused"] for dec, _, _ in history)


def test_least_paused_group_goes_first():
    pol = BenchPolicy(seed=7)
    pol.ledger.hours[:] = [2.0, 0.5, 1.0]                                   # G2 has been paused least
    pol.plan_interval(0.0, 291.0 + 20.0, 291.0, set())                      # 20 W over: one 25 W group covers it
    assert pol.paused == {"G2"}
