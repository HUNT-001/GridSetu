"""The MATLAB export spreads the feeder over buses without creating or losing power."""
import numpy as np
import pandas as pd
import pytest

from gridsetu.matlab_export import (CRITICAL_BUS, N_HOME_BUSES, bus_profiles, bus_table, export,
                                    feeder_import_from_buses, home_bus)


@pytest.mark.parametrize("variant", ["baseline", "gridsetu"])
def test_bus_loads_sum_to_feeder_import_every_step(week, variant):
    res = week.feeder[variant]
    df = bus_profiles(week.sc, week.feeder_loads, res)
    assert len(df) == week.sc.n_steps * (N_HOME_BUSES + 1)
    np.testing.assert_allclose(feeder_import_from_buses(df), res.ts["import"].values, atol=1e-2)
    assert (df["p_kw"] >= -1e-9).all() and (df["pv_kw"] >= -1e-9).all()
    assert (df.loc[df.bus_id != 0, "battery_kw"] == 0).all()


def test_tripped_feeder_serves_only_tier1_on_the_battery(week):
    df = bus_profiles(week.sc, week.feeder_loads, week.feeder["gridsetu"])
    off = df[df.energized == 0]
    assert len(off), "the stress week should contain trips"
    crit = set(CRITICAL_BUS.values())
    homes_only = off[(off.bus_id != 0) & ~off.bus_id.isin(crit)]
    # home-only buses carry at most their share of core street lighting
    assert homes_only.p_kw.max() < 1.0
    base = bus_profiles(week.sc, week.feeder_loads, week.feeder["baseline"])
    assert base.loc[base.energized == 0, "p_kw"].abs().max() == 0


def test_bus_table_layout(week):
    fl = week.feeder_loads
    t = bus_table(fl.hh_load.shape[0], fl.critical)
    assert list(t.bus_id) == list(range(N_HOME_BUSES + 1))
    assert (t.n_homes[1:] == 20).all() and t.n_homes.sum() == fl.hh_load.shape[0]
    assert t.groupby("circuit").size().to_dict() == {"A": 7, "B": 7, "C": 7, "TX": 1}
    for name, bus in CRITICAL_BUS.items():
        assert name in t.loc[t.bus_id == bus, "critical"].item()
    assert home_bus(420)[[0, 19, 20, 419]].tolist() == [1, 1, 2, 21]


def test_export_writes_files(week, tmp_path):
    files = export(tmp_path / "out", tmp_path / "matlab" / "f07_buses.csv", {"stress": week}, log=lambda *a: None)
    names = {f.name for f in files}
    assert {"f07_profiles_stress_baseline.csv", "f07_profiles_stress_gridsetu.csv", "f07_buses.csv"} <= names
    df = pd.read_csv(tmp_path / "out" / "f07_profiles_stress_gridsetu.csv")
    assert list(df.columns) == ["timestamp", "bus_id", "p_kw", "battery_kw", "pv_kw", "energized"]
