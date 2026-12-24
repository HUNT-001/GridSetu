"""Sustainability of GridSetu on feeder F07: carbon, diesel and water, with nothing left out.

    python -m gridsetu sustainability       # writes outputs/sustainability/ (about 5 minutes)

What is counted, per headline month (3 normal weeks + 1 stress week, mean of 3 seeds):
  * grid energy: every extra kWh GridSetu draws, including battery losses and the energy that homes now
    use because they are no longer dark, times CEA's grid factor
  * battery making: spread over its life
  * diesel: what the same kWh of avoided outage would emit from a small generator
  * the same with more community solar at the battery site, and "today" with the same extra solar, so the
    solar's own effect is not credited to GridSetu
Three grid factors are always shown. The weighted average is the usual accounting figure; the operating
margin (thermal plants only) is the harshest reading for extra demand.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SEEDS = (42, 142, 242)
MONTHS = 13                      # 13 stress + 39 normal weeks = 13 headline months, as in economics.annual
COMMUNITY_KWP = (60, 110, 160)

CEA = "https://cea.nic.in/api/cdm-report-version/view-pdf/en/82"
INPUTS = {
    "grid_average": {"value": 0.675, "unit": "kg CO2/kWh", "tag": "SOURCED", "url": CEA,
                     "note": "CEA CO2 Baseline Database v22.0 (Aug 2026), FY 2025-26 weighted average incl. renewables"},
    "grid_combined_margin": {"value": 0.705, "unit": "kg CO2/kWh", "tag": "SOURCED", "url": CEA, "note": "same report, combined margin"},
    "grid_operating_margin": {"value": 0.963, "unit": "kg CO2/kWh", "tag": "SOURCED", "url": CEA,
                              "note": "same report, operating margin: thermal plants only"},
    "diesel_kg_per_litre": {"value": 2.68, "unit": "kg CO2/litre", "tag": "ASSUMED", "note": "usual combustion factor; fuel production not counted"},
    "genset_kwh_per_litre": {"value": 3.0, "unit": "kWh/litre", "tag": "ASSUMED", "note": "config/city.yaml economics, small generator"},
    "battery_making": {"value": 117.7, "unit": "kg CO2e/kWh", "tag": "SOURCED",
                       "url": "https://www.cobaltinstitute.org/wp-content/uploads/2025/04/CI-Battery-LCA-Report-V5-2.pdf",
                       "note": "LFP pack, Minviro life cycle assessment (2024); other studies give 54 to 152"},
    "battery_life_years": {"value": 10, "unit": "years", "tag": "ASSUMED", "note": "contract length used in the business case"},
    "pump_head_m": {"value": 30, "unit": "m", "tag": "ASSUMED", "note": "borewell or overhead tank lift"},
    "pump_efficiency": {"value": 0.5, "unit": "", "tag": "ASSUMED", "note": "pump and motor together"},
    "plant_water_m3_per_mwh": {"value": 3.0, "unit": "m3/MWh", "tag": "SOURCED", "url": "https://www.cag.org.in/newsletters/public-newsense/water-consumption-data-thermal-power-plants",
                               "note": "MoEFCC limit for coal plants built after 1 Jan 2017; upper bound here, as not all grid power is coal"},
}
FACTORS = ("grid_average", "grid_combined_margin", "grid_operating_margin")


def _v(k):
    return INPUTS[k]["value"]


def _week(wk, variant: str) -> dict:
    ts, m, dt = wk.feeder[variant].ts, wk.feeder[variant].metrics, wk.sc.dt_h
    dark = (ts["tier1_unserved"] > 1e-3).to_numpy()
    return {"import_kwh": float(ts["import"].sum() * dt), "unserved_kwh": float(m["total_unserved_kwh"]),
            "solar_used_kwh": float(ts["solar_used"].sum() * dt), "solar_available_kwh": float(ts["solar_avail"].sum() * dt),
            "critical_outage_h": float(m["critical_outage_hours"]), "saidi_h": float(m["saidi_h"]),
            "pump_lost_kwh": float(wk.feeder_loads.critical["water_pumping"][dark].sum() * dt)}


def simulate(kwp: float) -> dict:
    """Mean headline month with ``kwp`` of community solar, for today's operation and GridSetu."""
    from .simulate import stress_and_representative
    rows = {"baseline": [], "gridsetu": []}
    for s in SEEDS:
        r = stress_and_representative(None, {"simulation": {"seed": s}, "pilot_feeder": {"community_solar_kwp": kwp}}, verbose=False)
        for v in rows:
            st, rp = _week(r["stress"], v), _week(r["representative"], v)
            rows[v].append({k: st[k] + 3 * rp[k] for k in st})
    return {v: {k: float(np.mean([x[k] for x in xs])) for k in xs[0]} for v, xs in rows.items()}


def hamlet() -> dict:
    """The isolated microgrid (no grid): litres and CO2 per kWh actually delivered, one stress week."""
    out = {}
    r = json.loads((ROOT / "outputs" / "results.json").read_text(encoding="utf-8"))["island_microgrid"]
    for s, m in r.items():
        diesel_kwh = m["diesel_litres"] / 0.30                                   # config diesel_l_per_kwh
        served = diesel_kwh / (1 - m["renewable_fraction_pct"] / 100)
        out[s] = {"diesel_litres_week": round(m["diesel_litres"]), "served_kwh_week": round(served),
                  "unserved_kwh_week": round(m["unserved_kwh"]), "kg_co2_per_kwh_served": round(m["co2_kg"] / served, 3)}
    return out


def evaluate(sims: dict) -> dict:
    today = sims[60]["baseline"]
    diesel = _v("diesel_kg_per_litre") / _v("genset_kwh_per_litre")
    making_month = _v("battery_making") * 200 / _v("battery_life_years") / MONTHS
    cases = {}
    for kwp, s in sims.items():
        for v, r in s.items():
            if kwp == 60 and v == "baseline":
                continue
            extra = r["import_kwh"] - today["import_kwh"]
            avoided = today["unserved_kwh"] - r["unserved_kwh"]
            making = making_month if v == "gridsetu" else 0.0
            c = {"community_solar_kwp": kwp, "operation": v, "extra_grid_kwh_month": round(extra), "outage_avoided_kwh_month": round(avoided),
                 "saidi_h_month": round(r["saidi_h"], 2), "critical_outage_h_month": round(r["critical_outage_h"], 2),
                 "solar_used_pct": round(100 * r["solar_used_kwh"] / r["solar_available_kwh"], 1),
                 "change_t_co2_year": {f: round((extra * _v(f) + making) * MONTHS / 1000, 1) for f in FACTORS}}
            if v == "gridsetu":
                c["kg_co2_per_kwh_avoided"] = {f: round((extra * _v(f) + making) / avoided, 3) for f in FACTORS}
            cases[f"{v}_{kwp}"] = c
    # solar size at which GridSetu draws no more grid energy than today, and at which its CO2 including the battery is zero
    k = np.array(sorted(sims), float)
    ex = np.array([cases[f"gridsetu_{int(x)}"]["extra_grid_kwh_month"] for x in k], float)
    neutral = float(np.interp(0, ex[::-1], k[::-1])) if ex.min() < 0 < ex.max() else None
    co2 = ex * _v("grid_average") + making_month
    neutral_co2 = float(np.interp(0, co2[::-1], k[::-1])) if co2.min() < 0 < co2.max() else None
    g = cases["gridsetu_60"]
    avoided_yr = g["outage_avoided_kwh_month"] * MONTHS
    m3 = 1000 * 9.81 * _v("pump_head_m") / 3.6e6 / _v("pump_efficiency")          # kWh per m3
    return {"today": {k_: round(v_, 1) for k_, v_ in today.items()}, "cases": cases,
            "diesel_kg_co2_per_kwh": round(diesel, 3),
            "energy_neutral_community_solar_kwp": None if neutral is None else round(neutral),
            "carbon_neutral_community_solar_kwp": None if neutral_co2 is None else round(neutral_co2),
            "battery_making_t": round(_v("battery_making") * 200 / 1000, 1),
            "diesel_equivalent": {"litres_year": round(avoided_yr / _v("genset_kwh_per_litre")),
                                  "t_co2_year": round(avoided_yr * diesel / 1000, 1),
                                  "note": "if every avoided kWh of outage had come from small diesel sets; today most of it is simply missing"},
            "water": {"pump_kwh_lost_today_month": round(today["pump_lost_kwh"]), "pump_kwh_lost_gridsetu_month": round(sims[60]["gridsetu"]["pump_lost_kwh"]),
                      "pumped_water_restored_m3_month": round((today["pump_lost_kwh"] - sims[60]["gridsetu"]["pump_lost_kwh"]) / m3),
                      "power_plant_water_extra_m3_month_max": round(g["extra_grid_kwh_month"] / 1000 * _v("plant_water_m3_per_mwh"))},
            "hamlet": hamlet()}


def _chart(res: dict, path: Path) -> None:
    import matplotlib.pyplot as plt
    from .plots import AMBER, GREY, INK, MUTED, TEAL, TEAL_LIGHT, _save, _sim_tag, _style
    _style()
    d, c = res["diesel_kg_co2_per_kwh"], res["cases"]
    names = [("gridsetu_60", "GridSetu\n60 kWp (now)", TEAL_LIGHT), ("gridsetu_110", "GridSetu\n110 kWp", TEAL)]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(0, d, 0.55, color=GREY)
    ax.text(0, d + 0.02, f"{d:.2f}", ha="center", color=INK, fontweight="bold")
    for i, (k, _, col) in enumerate(names, 1):
        e = c[k]["kg_co2_per_kwh_avoided"]
        a, hi = e["grid_average"], e["grid_operating_margin"]
        ax.bar(i, a, 0.55, color=col)
        if hi > a > 0:
            ax.plot([i + 0.36, i + 0.36], (a, hi), color=AMBER, lw=3, solid_capstyle="round")
            ax.text(i + 0.41, hi, f"{hi:.2f} if the extra\npower is all thermal", va="center", fontsize=9, color=MUTED)
        ax.text(i, max(a, 0) + 0.02, f"{a:.2f}".replace("-", "−"), ha="center", color=INK, fontweight="bold")
    ax.axhline(0, color=INK, lw=0.8)
    ax.axhline(d, color=GREY, lw=1, ls="--")
    ax.set_xlim(-0.5, 2.6)
    ax.set_xticks([0, 1, 2], ["Small diesel\ngenerator", *(n for _, n, _ in names)])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("kg CO₂ per kWh of outage avoided")
    ax.set_title("With 50 kWp more shared solar, GridSetu adds no carbon", loc="left")
    fig.subplots_adjust(bottom=0.2)
    _sim_tag(fig, "SIMULATION, headline month, mean of 3 runs · CEA grid factors FY 2025-26 · battery manufacture included")
    _save(fig, path)


def run_study(out_dir: str | Path = "outputs/sustainability") -> dict:
    res = {"about": {"label": "SIMULATION with sourced emission factors; synthetic load and weather",
                     "month": "3 normal weeks + 1 stress week, mean of 3 seeds; a year is 13 such months", "inputs": INPUTS},
           **evaluate({k: simulate(k) for k in COMMUNITY_KWP})}
    out = Path(out_dir)
    (out / "charts").mkdir(parents=True, exist_ok=True)
    (out / "sustainability.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    _chart(res, out / "charts" / "co2_per_kwh.png")
    return res
