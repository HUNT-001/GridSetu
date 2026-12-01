"""Candidate LV layouts for pilot feeder F07 at the evening peak (docs/TOPOLOGY.md, sections 3 and 5).

One load-flow snapshot per layout at the stress-week baseline peak, on the conductor and
transformer data in ``matlab/f07_params.json`` (aerial bunched cable since the reconductoring),
solved with the same backward/forward sweep as the LV study (``lvnetwork.network`` and ``bfs``).
The peak load is spread evenly over each layout's buses; layout A is also solved with the
actual per-bus loads, as a check against the 15-minute study.

This is a planning snapshot, not a week-long simulation: it says what each layout does to
voltage, loading and losses at the worst step, not how GridSetu's results would change.

    python -m gridsetu layout-study          # writes outputs/lv/layouts.json
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .lvnetwork import PARAMS, bfs, load_params, network

# Transformer data for the smaller units. ASSUMPTION, to verify against IS 1180 Level 2 tables:
# 4.5% impedance as for the 315 kVA unit; load loss 1.5% (100 kVA) and 1.1% (250 kVA) of rating;
# no-load loss in the same proportion to load loss as the 315 kVA unit.
SMALL_DT = {100.0: {"impedance_pct": 4.5, "load_loss_pct": 1.5},
            250.0: {"impedance_pct": 4.5, "load_loss_pct": 1.1}}

# name: (transformers, kVA each, circuits per transformer, circuit length m). Seven buses per circuit.
LAYOUTS = {
    "A": (1, 315.0, 3, 600.0),     # today's assumed layout (f07_params.json topology)
    "B": (1, 315.0, 6, 350.0),
    "C": (3, 100.0, 3, 350.0),
    "D": (4, 100.0, 3, 300.0),
    "E": (2, 250.0, 4, 400.0),
}

# Drop budget (section 3): share of the voltage left for the LT line after the transformer's drop.
# ASSUMPTION: about 4% of the 6% limit; an evenly loaded circuit's far end sees about half the
# drop of the same load lumped at the end.
LINE_DROP_BUDGET_PCT = 4.0
EVEN_LOAD_FACTOR = 0.5


def _transformer(p: dict, kva: float) -> dict:
    tr = copy.deepcopy(p["transformer"])
    if kva == tr["rating_kva"]:
        return tr
    d = SMALL_DT[kva]
    nll_share = tr["no_load_loss_w"] / tr["load_loss_w"]
    tr.update(rating_kva=kva, impedance_pct=d["impedance_pct"],
              load_loss_w=d["load_loss_pct"] / 100 * kva * 1000)
    tr["no_load_loss_w"] = nll_share * tr["load_loss_w"]
    return tr


def _solve(p: dict, kva: float, circuits: int, length_m: float, bus_kw: np.ndarray) -> dict:
    """One transformer and its circuits; bus_kw has circuits x buses_per_circuit entries."""
    q = copy.deepcopy(p)
    q["transformer"] = _transformer(p, kva)
    q["base_kva"] = kva
    q["topology"] = {**p["topology"], "circuits": circuits, "circuit_length_m": length_m}
    net = network(q)
    tanphi = np.tan(np.arccos(p["load_power_factor"]))
    s = np.zeros(net["n_bus"] + 1, dtype=complex)
    s[1:] = (bus_kw + 1j * tanphi * bus_kw) / kva
    v, i_br, _ = bfs(net, s, p["solver"]["tol_pu"], p["solver"]["max_iter"])
    s_src = net["v_src"] * np.conj(i_br[0])
    return {"v_min": float(np.abs(v[1:]).min()),
            "loading": float(abs(s_src)),               # pu of the rating (base = rating)
            "line_kw": float(np.sum(np.abs(i_br[1:]) ** 2 * net["z"][1:].real)) * kva,
            "dt_cu_kw": float(abs(i_br[0]) ** 2 * net["z"][0].real) * kva}


def run_layouts(in_dir: str | Path = "outputs/matlab", out_dir: str | Path = "outputs/lv",
                params_path: str | Path = PARAMS) -> dict:
    p = load_params(params_path)
    ind = Path(in_dir)
    loads = pd.read_csv(ind / "f07_loads_stress_baseline.csv", index_col=0, parse_dates=True)
    feeder = pd.read_csv(ind / "f07_feeder_stress_baseline.csv", index_col=0, parse_dates=True)
    total = loads.sum(axis=1)[feeder["energized"] == 1]
    t = total.idxmax()
    peak_kw = float(total.max())
    bpc = p["topology"]["buses_per_circuit"]

    layouts = {}
    for name, (n_dt, kva, circ, length) in LAYOUTS.items():
        per_bus = peak_kw / (n_dt * circ * bpc)
        r = _solve(p, kva, circ, length, np.full(circ * bpc, per_bus))
        line, cu = n_dt * r["line_kw"], n_dt * r["dt_cu_kw"]
        layouts[name] = {
            "transformers": n_dt, "kva_each": kva, "circuits_per_transformer": circ, "circuit_length_m": length,
            "homes_per_transformer": round(1090 / n_dt),
            "min_voltage_pu": round(r["v_min"], 4),
            "transformer_loading_pu": round(r["loading"], 4),
            "line_loss_kw": round(line, 2),
            "transformer_copper_loss_kw": round(cu, 2),
            "loss_pct_of_load": round(100 * (line + cu) / peak_kw, 2),
        }
    a = LAYOUTS["A"]
    actual = _solve(p, a[1], a[2], a[3], loads.loc[t].to_numpy(dtype=float))

    ln = p["line"]
    tanphi = np.tan(np.arccos(p["load_power_factor"]))
    vn = p["v_nominal_ll_v"]
    drop_pct_per_kw_km = 100 * (ln["r_ohm_per_km"] + ln["x_ohm_per_km"] * tanphi) * 1000 / vn ** 2
    budget = LINE_DROP_BUDGET_PCT / (EVEN_LOAD_FACTOR * drop_pct_per_kw_km)
    circuit_kw = peak_kw / a[2]
    doc = {
        "about": {
            "what": "one load-flow snapshot per candidate LV layout at the stress-week baseline evening peak",
            "conductor": ln["conductor"],
            "peak_step": str(t), "peak_load_kw": round(peak_kw, 2),
            "load_spread": "peak load spread evenly over each layout's buses",
            "assumptions": {"small_transformers": SMALL_DT, "line_drop_budget_pct": LINE_DROP_BUDGET_PCT,
                            "even_load_factor": EVEN_LOAD_FACTOR},
            "source": "matlab/f07_params.json, outputs/matlab/f07_*_stress_baseline.csv; solver lvnetwork.bfs",
        },
        "layouts": layouts,
        "layout_a_actual_loads": {"min_voltage_pu": round(actual["v_min"], 4),
                                  "transformer_loading_pu": round(actual["loading"], 4)},
        "drop_budget": {
            "drop_pct_per_kw_km": round(drop_pct_per_kw_km, 4),
            "budget_kw_km": round(budget, 2),
            "max_length_m_for_110_kw": round(1000 * budget / 110),
            "max_kw_on_600_m": round(budget / 0.6, 1),
            "today_circuit_kw": round(circuit_kw, 1),
            "today_over_budget_factor": round(circuit_kw * a[3] / 1000 / budget, 2),
        },
    }
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "layouts.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return doc
