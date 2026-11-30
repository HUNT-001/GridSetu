"""Looking ahead on pilot feeder F07: more rooftop solar, an ageing battery, second-life batteries.

    python -m gridsetu futures          # writes outputs/futures/futures.json and a chart

1. Rooftop solar at 1x, 2x and 3x today's 90 kWp (India's 2047 rooftop ambitions). For each, the
   simulator runs one seed's stress and representative weeks, and the low-voltage model (storage
   split across the circuits) checks midday reverse power flow and overvoltage at the transformer
   and along the circuits. What GridSetu adds: the battery soaks up the midday surplus that would
   otherwise be curtailed at the transformer's export limit.
2. Battery ageing: usable capacity falls about 25% in the first decade (20 to 30%; SOURCED). We
   rerun the feeder with the battery at 100%, 87.5% and 75% of its energy (years 0, 5, 10) and find
   how much of the reliability benefit is lost if capacity is not topped up.
3. Second-life EV batteries: retired packs keep 70 to 80% of their capacity (SOURCED); price and
   life are ASSUMED. A cost option for the battery service, not a simulation.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SEED = 42

INPUTS = {
    "rooftop_today_kwp": {"value": 90, "tag": "SOURCED", "note": "config/city.yaml pilot_feeder.rooftop_solar_kwp"},
    "multipliers": {"value": [1, 2, 3, 10], "tag": "ASSUMED",
                    "note": "2x and 3x today's rooftop solar, and 10x: 900 kWp, about 300 of the 1,090 homes with "
                            "3 kWp each, the system size PM Surya Ghar subsidises in full"},
    "fade_first_decade": {
        "value": 0.25, "tag": "SOURCED",
        "note": "grid-scale LFP batteries lose 20 to 30% of capacity in their first decade; central value "
                "(Energy-Storage.news, 'The degradation of LFP cells in BESS')",
        "url": "https://www.energy-storage.news/the-degradation-of-lfp-cells-in-bess/"},
    "second_life_remaining_capacity": {
        "value": 0.75, "tag": "SOURCED",
        "note": "retired EV batteries keep 70 to 80% of their original capacity (WRI, June 2026)",
        "url": "https://wri.org/insights/second-life-ev-batteries-clean-energy-access"},
    "second_life_price_vs_new": {"value": 0.5, "tag": "ASSUMED",
                                 "note": "price per nameplate kWh, repurposed and tested, relative to new"},
    "second_life_years": {"value": 5, "tag": "ASSUMED", "note": "useful life before replacement, against 10 for new"},
}


def _v(k):
    return INPUTS[k]["value"]


def _monthly(res: dict, variant: str) -> dict:
    from .runner import monthly_composite
    return monthly_composite(res["stress"].feeder[variant].metrics, res["representative"].feeder[variant].metrics)


def _lv_checks(res: dict, p: dict) -> dict:
    """Reverse flow and overvoltage on the LV model, storage split across the circuits."""
    from .lvnetwork import run_case
    from .matlab_export import bus_loads
    out = {}
    stor = p["scenarios"]["gridsetu_distributed"]["storage_buses"]
    for variant, buses in (("baseline", []), ("gridsetu", stor)):
        rev_h, v_max, over_bh, p_min = 0.0, 0.0, 0.0, 0.0
        for week in ("stress", "representative"):
            wk = res[week]
            loads, feeder = bus_loads(wk.feeder_loads, wk.feeder[variant])
            df = run_case(loads, feeder, p, buses)
            on = df["energized"] == 1
            rev_h += float((df.loc[on, "p_dt_kw"] < 0).sum() * 0.25)
            p_min = min(p_min, float(df.loc[on, "p_dt_kw"].min()))
            v_max = max(v_max, float(df["v_max_pu"].max()))
            over_bh += float(df["n_bus_over"].sum() * 0.25)
        out[variant] = {"reverse_flow_hours_2wk": round(rev_h, 2), "max_reverse_kw": round(-p_min, 1),
                        "max_voltage_pu": round(v_max, 4), "overvoltage_bus_hours_2wk": round(over_bh, 2)}
    return out


def solar_study(p: dict) -> list[dict]:
    from .simulate import stress_and_representative
    rows = []
    for m in _v("multipliers"):
        kwp = _v("rooftop_today_kwp") * m
        res = stress_and_representative(None, {"simulation": {"seed": SEED},
                                               "pilot_feeder": {"rooftop_solar_kwp": kwp}}, verbose=False)
        b, g = _monthly(res, "baseline"), _monthly(res, "gridsetu")
        rows.append({
            "rooftop_kwp": kwp,
            "solar_used_pct": {"baseline": round(b["solar_utilisation_pct"], 1), "gridsetu": round(g["solar_utilisation_pct"], 1)},
            "evening_unserved_kwh_month": {"baseline": round(b["evening_window_unserved_kwh"], 1),
                                           "gridsetu": round(g["evening_window_unserved_kwh"], 1)},
            "battery_discharge_kwh_month": round(g["battery_discharge_kwh"], 1),
            "lv": _lv_checks(res, p),
        })
    return rows


def ageing_study() -> dict:
    from .simulate import stress_and_representative
    fade = _v("fade_first_decade")
    years = [0, 5, 10]
    rows = []
    base_avoided = None
    for y in years:
        soh = 1 - fade * y / 10
        res = stress_and_representative(None, {"simulation": {"seed": SEED},
                                               "pilot_feeder": {"battery": {"energy_kwh": 200 * soh}}}, verbose=False)
        b, g = _monthly(res, "baseline"), _monthly(res, "gridsetu")
        avoided = b["total_unserved_kwh"] - g["total_unserved_kwh"]
        base_avoided = base_avoided or avoided
        rows.append({"year": y, "usable_kwh": round(200 * soh, 1),
                     "evening_unserved_kwh_month": round(g["evening_window_unserved_kwh"], 1),
                     "unserved_avoided_kwh_month": round(avoided, 1),
                     "benefit_vs_new_pct": round(100 * avoided / base_avoided, 1)})
    ys = np.array(years, float)
    ben = np.array([r["benefit_vs_new_pct"] for r in rows])
    ten_year_mean = float(np.trapezoid(ben, ys) / (ys[-1] - ys[0])) if hasattr(np, "trapezoid") \
        else float(np.trapz(ben, ys) / (ys[-1] - ys[0]))
    return {"rows": rows, "ten_year_mean_benefit_vs_new_pct": round(ten_year_mean, 1)}


def second_life(econ: dict) -> dict:
    battery = econ["annual"]["costs_inr_per_year"]["battery"]
    rem, price, yrs = _v("second_life_remaining_capacity"), _v("second_life_price_vs_new"), _v("second_life_years")
    nameplate_factor = 1 / rem                         # buy more nameplate to get 200 kWh usable
    # the new-battery service is priced over a 10-year contract; a second-life pack is replaced after `yrs`
    factor = price * nameplate_factor * (10 / yrs)
    return {"nameplate_kwh_for_200_usable": round(200 * nameplate_factor), "cost_vs_new": round(factor, 2),
            "breakeven_price_vs_new_at_assumed_life": round(rem * yrs / 10, 3),
            "breakeven_life_years_at_assumed_price": round(10 * price / rem, 1),
            "battery_service_inr_per_year": {"new": round(battery), "second_life": round(battery * factor)}}


def run_study(out_dir: str | Path = "outputs/futures") -> dict:
    from .lvnetwork import load_params
    p = load_params()
    econ = json.loads((ROOT / "outputs" / "economics" / "economics.json").read_text(encoding="utf-8"))
    res = {"about": {"label": "SIMULATION, one seed (42), monthly composite; LV checks on two weeks.",
                     "inputs": INPUTS},
           "rooftop_solar": solar_study(p),
           "battery_ageing": ageing_study(),
           "second_life": second_life(econ)}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "futures.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    _chart(res, out / "rooftop_solar.png")
    return res


def _chart(res: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from .plots import GREY, INK, SIM_LABEL, TEAL
    rows = res["rooftop_solar"]
    x = np.arange(len(rows))
    lab = [f"{r['rooftop_kwp']} kWp\n({r['rooftop_kwp'] // 90}x today)" for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.4), dpi=200)
    w = 0.38
    a1.bar(x - w / 2, [r["solar_used_pct"]["baseline"] for r in rows], w, color=GREY, label="Without GridSetu")
    a1.bar(x + w / 2, [r["solar_used_pct"]["gridsetu"] for r in rows], w, color=TEAL, label="With GridSetu")
    a1.set_xticks(x, lab); a1.set_ylabel("Solar energy used (%)"); a1.set_ylim(0, 105)
    a1.set_title("Rooftop solar the feeder can use", loc="left", fontweight="bold")
    a1.legend(frameon=False, fontsize=8.5, loc="lower left")
    a2.bar(x - w / 2, [r["lv"]["baseline"]["max_voltage_pu"] for r in rows], w, color=GREY, label="Without GridSetu")
    a2.bar(x + w / 2, [r["lv"]["gridsetu"]["max_voltage_pu"] for r in rows], w, color=TEAL, label="With GridSetu")
    a2.axhline(1.06, color=INK, lw=1.2, ls="--"); a2.text(-0.45, 1.062, "upper limit 1.06 pu", fontsize=8, color=INK)
    a2.set_xticks(x, lab); a2.set_ylabel("Highest bus voltage (pu)"); a2.set_ylim(0.95, max(1.1, max(r["lv"]["baseline"]["max_voltage_pu"] for r in rows) + 0.02))
    a2.set_title("Highest voltage on the LV feeder", loc="left", fontweight="bold")
    for a in (a1, a2):
        a.grid(axis="y", alpha=0.3)
    fig.text(0.99, 0.01, SIM_LABEL + " · one seed, two weeks for the LV check", ha="right", fontsize=7, color=GREY)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
