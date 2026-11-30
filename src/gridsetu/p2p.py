"""Peer-to-peer sharing on pilot feeder F07: a ledger for rooftop solar shared between neighbours.

    python -m gridsetu p2p              # writes outputs/p2p/p2p.json

Physically, a rooftop's midday surplus already flows to the neighbours on the same street; what is
missing is the record of it. GridSetu's edge controller has every meter's 15-minute reading, so it
can keep that record:

* each step, a solar home's surplus (generation above its own use) is matched to neighbours'
  demand on the same feeder, pro rata, and recorded as a local trade;
* surplus the neighbours cannot use is offered to the community battery (up to its charging
  headroom) and credited to its owners; the battery returns it in the evening;
* only what is left is exported, or curtailed at the transformer's export limit.

Every solar home is paid the same local price for its shared energy; buyers pay it instead of the
DISCOM tariff. The ledger is settled through the DISCOM's bill (DISCOM-mediated sharing): no
money moves between households directly. Prices are ASSUMED. Run for today's rooftop solar and for
PM Surya Ghar scale (300 homes with 3 kWp each).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

INPUTS = {
    "kwp_per_solar_home": {"value": 3.0, "tag": "SOURCED",
                           "note": "the system size PM Surya Ghar subsidises in full"},
    "scenarios_kwp": {"value": [90, 900], "tag": "ASSUMED",
                      "note": "today's 90 kWp (30 solar homes) and 900 kWp (300 solar homes)"},
    "local_price_inr_kwh": {"value": 4.0, "tag": "ASSUMED",
                            "note": "paid to the seller and by the buyer; between a feed-in rate and the domestic tariff"},
    "battery_charge_headroom_kw": {"value": 100.0, "tag": "SOURCED", "note": "battery power rating, config/city.yaml"},
    "export_limit_kw": {"value": 25.0, "tag": "SOURCED", "note": "config/city.yaml pilot_feeder.export_limit_kw"},
}
WEEKS_PER_MONTH = 52 / 12


def _v(k):
    return INPUTS[k]["value"]


def ledger(hh_load: np.ndarray, other_load: np.ndarray, pv_total: np.ndarray, n_solar: int,
           dt: float = 0.25) -> dict:
    """hh_load (n_hh, T) kW; other_load (T,) kW for workshops and critical loads; pv_total (T,) kW."""
    n_hh, T = hh_load.shape
    pv_each = pv_total / n_solar                                    # same panel on every solar home
    solar = np.zeros(n_hh, bool)
    solar[np.linspace(0, n_hh - 1, n_solar).astype(int)] = True     # spread along the feeder
    own = hh_load[solar]                                            # (n_solar, T)
    surplus = np.clip(pv_each - own, 0, None)                       # (n_solar, T)
    self_used = np.minimum(pv_each, own).sum()
    deficit_neigh = hh_load[~solar].sum(axis=0) + other_load + np.clip(own - pv_each, 0, None).sum(axis=0)
    s_tot = surplus.sum(axis=0)
    shared = np.minimum(s_tot, deficit_neigh)
    left = s_tot - shared
    to_batt = np.minimum(left, _v("battery_charge_headroom_kw"))
    left2 = left - to_batt
    exported = np.minimum(left2, _v("export_limit_kw"))
    beyond = left2 - exported                                       # reverse flow above the limit
    # credits: each seller's share of the step's shared + stored energy
    frac = np.divide(surplus, s_tot, out=np.zeros_like(surplus), where=s_tot > 0)
    credit_kwh = (frac * (shared + to_batt)).sum(axis=1) * dt       # per seller
    price = _v("local_price_inr_kwh")
    k = lambda x: float(np.sum(x) * dt)                             # noqa: E731
    gen = k(pv_total)
    return {
        "solar_homes": n_solar,
        "generation_kwh": round(gen, 1),
        "used_at_home_pct": round(100 * self_used * dt / gen, 1) if gen else 0.0,
        "shared_with_neighbours_pct": round(100 * k(shared) / gen, 1) if gen else 0.0,
        "stored_in_community_battery_pct": round(100 * k(to_batt) / gen, 1) if gen else 0.0,
        "exported_pct": round(100 * k(exported) / gen, 1) if gen else 0.0,
        "beyond_export_limit_pct": round(100 * k(beyond) / gen, 1) if gen else 0.0,
        "credit_per_solar_home_inr_month": round(float(credit_kwh.mean()) * price * WEEKS_PER_MONTH, 0),
        "buyers_saving_basis": "buyers pay the local price instead of the DISCOM tariff for shared energy",
    }


def run_study(out_dir: str | Path = "outputs/p2p", seed: int = 42) -> dict:
    from .simulate import stress_and_representative
    rows = []
    for kwp in _v("scenarios_kwp"):
        res = stress_and_representative(None, {"simulation": {"seed": seed},
                                               "pilot_feeder": {"rooftop_solar_kwp": kwp}}, verbose=False)
        fl = res["representative"].feeder_loads
        other = fl.ent_load.sum(axis=0) + fl.tier1
        n_solar = int(round(kwp / _v("kwp_per_solar_home")))
        rows.append({"rooftop_kwp": kwp, **ledger(fl.hh_load, other, fl.rooftop_pv, n_solar)})
    res = {"about": {"label": "SIMULATION: representative week, one seed; a sharing ledger on the simulated "
                              "meter readings, settled through the DISCOM bill.", "inputs": INPUTS},
           "scenarios": rows}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "p2p.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res
