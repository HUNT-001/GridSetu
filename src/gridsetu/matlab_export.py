"""Bus-level load profiles of pilot feeder F07 for the independent MATLAB load-flow model.

The Python feeder model is a single power balance at the feeder head. The MATLAB model needs
the same energy spread over a radial low-voltage network, so this module places every load and
source of the feeder on a fixed bus layout:

* bus 0 is the transformer's LV busbar: the GridSetu battery and the community solar plant;
* buses 1-21 are home buses, 7 per circuit on three radial circuits (A, B, C);
* home i sits on bus 1 + floor(i / 20); micro-enterprise j on bus 1 + floor(j * 21 / 35);
* the clinic, school and water pump sit on named buses; core street lighting is split evenly
  over the 21 home buses; rooftop solar (behind household meters) is split by homes per bus.

Every step keeps the feeder's power balance exactly:
    sum over buses of (p_kw - pv_kw - battery_kw) == feeder import from the Python model.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

N_CIRCUITS = 3
BUSES_PER_CIRCUIT = 7
CIRCUIT_LENGTH_M = 600.0
HOMES_PER_BUS = 20
CIRCUITS = "ABC"
# critical (Tier-1) loads on named buses: mid circuit A, mid circuit B, end of circuit C
CRITICAL_BUS = {"health_subcentre": 4, "school": 11, "water_pumping": 21}
SPREAD_CRITICAL = ("street_lighting_core",)
N_HOME_BUSES = N_CIRCUITS * BUSES_PER_CIRCUIT
COLUMNS = ["timestamp", "bus_id", "p_kw", "battery_kw", "pv_kw", "energized"]


def home_bus(n_hh: int) -> np.ndarray:
    """Bus of each household (1-based home buses)."""
    return 1 + np.minimum(np.arange(n_hh) // HOMES_PER_BUS, N_HOME_BUSES - 1)


def enterprise_bus(n_ent: int) -> np.ndarray:
    return 1 + (np.arange(n_ent) * N_HOME_BUSES) // max(n_ent, 1)


def bus_table(n_hh: int, critical_names) -> pd.DataFrame:
    """The fixed network layout: bus 0 is the LV busbar, then 7 buses per circuit."""
    unknown = set(critical_names) - set(CRITICAL_BUS) - set(SPREAD_CRITICAL)
    if unknown:
        raise ValueError(f"No bus assigned to critical load(s) {sorted(unknown)}")
    homes = np.bincount(home_bus(n_hh), minlength=N_HOME_BUSES + 1)
    rows = [{"bus_id": 0, "circuit": "TX", "position_m": 0.0, "n_homes": 0,
             "critical": "battery+community_pv"}]
    step = CIRCUIT_LENGTH_M / BUSES_PER_CIRCUIT
    for b in range(1, N_HOME_BUSES + 1):
        k = (b - 1) % BUSES_PER_CIRCUIT + 1
        crit = [n for n, bus in CRITICAL_BUS.items() if bus == b and n in critical_names]
        rows.append({"bus_id": b, "circuit": CIRCUITS[(b - 1) // BUSES_PER_CIRCUIT],
                     "position_m": round(k * step, 1), "n_homes": int(homes[b]),
                     "critical": "+".join(crit) or "none"})
    return pd.DataFrame(rows)


def bus_profiles(sc, fl, res) -> pd.DataFrame:
    """Long table (timestamp, bus_id, ...) for one simulated feeder variant.

    p_kw: load served at the bus; pv_kw: solar used at the bus; battery_kw: battery output
    (+ discharging, - charging, bus 0 only); energized: 1 when the feeder is connected to
    the grid, 0 when it is tripped (an intentional Tier-1 island on the battery included).
    """
    f = sc.feeder
    ts = res.ts
    status = res.extra["hh_status"]                    # (T, n_hh): 0 on, 1 Tier-3 paused, 2 dark
    n, n_hh = status.shape
    nb = N_HOME_BUSES + 1
    hb, eb = home_bus(n_hh), enterprise_bus(fl.ent_load.shape[0])
    H = np.zeros((n_hh, nb)); H[np.arange(n_hh), hb] = 1.0        # household -> bus
    M = np.zeros((fl.ent_load.shape[0], nb)); M[np.arange(len(eb)), eb] = 1.0
    homes = H.sum(axis=0)
    roof_share = homes / homes.sum()

    energized = ~(status == 2).all(axis=1)
    paused = (status == 1).T * fl.hh_tier3                      # (n_hh, T) kW of Tier-3 paused
    hh_served = (fl.hh_load - paused).T @ H                     # (T, nb)
    ent_bus = fl.ent_load.T @ M
    t2 = fl.ent_tier2 * fl.ent_optin[:, None]
    t2_bus = t2.T @ M
    t2_tot = t2.sum(axis=0)
    c2 = ts["curtail_t2"].values
    c2_bus = np.where(t2_tot[:, None] > 1e-9, t2_bus * (c2 / np.where(t2_tot > 1e-9, t2_tot, 1))[:, None], 0.0)
    c3_bus = paused.T @ H

    crit_bus = np.zeros((n, nb))
    for name, kw in fl.critical.items():
        if name in CRITICAL_BUS:
            crit_bus[:, CRITICAL_BUS[name]] += kw
        else:                                                   # spread over the home buses
            crit_bus[:, 1:] += kw[:, None] / N_HOME_BUSES

    # Rebound: curtailed energy served later. Track a queue per bus that mirrors the model's
    # single queue (filled by paused Tier-3 x shiftable share and paused Tier-2, emptied in
    # the same steps), and serve each step's rebound from the buses in proportion to it.
    share, dt = f["shiftable_share_tier3"], sc.dt_h
    rebound = ts["rebound"].values
    q = np.zeros(nb)
    reb_bus = np.zeros((n, nb))
    for t in range(n):
        if not energized[t]:
            continue
        if rebound[t] > 0 and q.sum() > 1e-12:
            take = rebound[t] * q / q.sum()
            reb_bus[t] = take
            q = np.maximum(q - take * dt, 0.0)
        q += (c3_bus[t] * share + c2_bus[t]) * dt

    p = np.where(energized[:, None], hh_served + ent_bus - c2_bus + crit_bus + reb_bus, 0.0)
    pv = np.zeros((n, nb))
    pv[:, 1:] = np.where(energized[:, None], fl.rooftop_pv[:, None] * roof_share[None, 1:], 0.0)
    pv[:, 0] = np.where(energized, fl.community_pv - ts["spill"].values, ts["solar_used"].values)
    batt = np.zeros((n, nb))
    batt[:, 0] = ts["battery_kw"].values

    # Tripped feeder: only Tier-1 is served, and only inside a GridSetu island
    t1_served = fl.tier1 - ts["tier1_unserved"].values
    island = ~energized & (t1_served > 1e-9)
    if island.any():
        p[island] = crit_bus[island] * (t1_served[island] / fl.tier1[island])[:, None]

    stamps = np.repeat(np.asarray(sc.index.strftime("%Y-%m-%d %H:%M")), nb)
    return pd.DataFrame({
        "timestamp": stamps,
        "bus_id": np.tile(np.arange(nb), n),
        "p_kw": p.ravel().round(4),
        "battery_kw": batt.ravel().round(4),
        "pv_kw": pv.ravel().round(4),
        "energized": np.repeat(energized.astype(int), nb),
    })[COLUMNS]


def feeder_import_from_buses(df: pd.DataFrame) -> np.ndarray:
    net = df["p_kw"] - df["pv_kw"] - df["battery_kw"]
    return net.groupby(df["timestamp"], sort=False).sum().values


def export(out: Path, buses_csv: Path, weeks: dict, variants=("baseline", "gridsetu"),
           log=print) -> list[Path]:
    """Write f07_profiles_<week>_<scenario>.csv for each week and variant, and the bus table."""
    out.mkdir(parents=True, exist_ok=True)
    written = []
    first = next(iter(weeks.values()))
    table = bus_table(first.feeder_loads.hh_load.shape[0], first.feeder_loads.critical)
    buses_csv.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(buses_csv, index=False)
    written.append(buses_csv)
    for wname, wk in weeks.items():
        for v in variants:
            res = wk.feeder[v]
            df = bus_profiles(wk.sc, wk.feeder_loads, res)
            err = np.abs(feeder_import_from_buses(df) - res.ts["import"].values).max()
            if err > 1e-2:
                raise RuntimeError(f"{wname}/{v}: bus loads differ from feeder import by {err:.4f} kW")
            path = out / f"f07_profiles_{wname}_{v}.csv"
            df.to_csv(path, index=False)
            written.append(path)
            log(f"  {path}  ({len(df)} rows, balance error {err:.1e} kW)")
    (out / "README.md").write_text(README, encoding="utf-8")
    written.append(out / "README.md")
    return written


README = """# Feeder F07 profiles for the MATLAB model

Written by `python -m gridsetu export-matlab`. One file per week (`stress`, `representative`) and
scenario (`baseline`, `gridsetu`), 15-minute steps, one row per bus per step.

| Column | Meaning |
|---|---|
| `timestamp` | Step start, `YYYY-MM-DD HH:MM` (simulated week) |
| `bus_id` | 0 = transformer LV busbar; 1-21 = home buses (see `matlab/f07_buses.csv`) |
| `p_kw` | Load served at the bus (homes, micro-enterprises, critical loads, rebound) |
| `pv_kw` | Solar used at the bus (rooftop on home buses, community plant on bus 0) |
| `battery_kw` | GridSetu battery at bus 0: + discharging, - charging (0 in the baseline) |
| `energized` | 1 = feeder on the grid; 0 = tripped (rotation, SPS or overload). With 0, only the Tier-1 loads may be served, by the battery as an island |

Power balance at every step: sum over buses of `p_kw - pv_kw - battery_kw` equals the feeder
import of the Python model (checked when the files are written, and by the test suite).

Layout: three radial circuits of 600 m (A: buses 1-7, B: 8-14, C: 15-21), 20 homes per bus;
home i is on bus 1 + floor(i/20). Clinic on bus 4, school on bus 11, water pump on bus 21;
core street lighting split evenly over buses 1-21; 35 micro-enterprises spread evenly;
rooftop solar split by homes per bus. Line impedances belong to the MATLAB model.
"""
