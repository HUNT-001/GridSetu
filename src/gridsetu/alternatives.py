"""What else could a DISCOM buy for this feeder? Alternatives, value of lost load and stress frequency.

    python -m gridsetu alternatives          # writes outputs/economics/alternatives.json
                                             #    and outputs/economics/stress_frequency.json

Every alternative runs through the same feeder model, weeks, seeds and random draws as the
baseline and GridSetu (src/gridsetu/feeder.py), except home inverters, which are applied to the
baseline's per-home supply record:

  transformer upgrade   baseline operation with the transformer capacity of layout D or E from
                        outputs/lv/layouts.json (the layouts in docs/TOPOLOGY.md), converted to kW
                        at today's ratio (300 kW for 315 kVA). No battery, no demand response.
  GridSetu              the current design, with smart plugs as in the headline business case
                        (economics.json): only in the targeted homes. A plug in every home is kept
                        as a sensitivity row (gridsetu_all_homes_plugs).
  both                  GridSetu with the upgraded transformer.
  battery only          the same battery on a simple local rule, no software (feeder.py).
  home inverters        a share of homes owns a 900 VA inverter with a 150 Ah 12 V lead-acid
                        battery; during an outage it keeps lights and fans on (0.25 kW) until
                        its 0.9 kWh runs out, and it recharges when supply returns. Like the
                        lifeline, a home on its inverter counts as supplied, not interrupted.
                        Inverters do not help the clinic, school or pump. Their recharging load on
                        the feeder is not added, which slightly flatters them.

Costs: annual cost and rupees per avoided home-outage-hour use economics.annual(), so the GridSetu
row equals economics.json. Anything whose price is PENDING_SOURCE in config/city.yaml
(economics.alternatives) is reported with status PENDING_SOURCE and no rupee figure.

Also here:
  targeted smart plugs  plugs only in homes whose evening Tier-3 load reaches 0.3 kW, re-simulated
                        so the loss of benefit is measured, not assumed, next to a plug in every home
  value of lost load    unserved energy avoided by GridSetu (headline plugs), split into homes, enterprises and
                        critical loads, each valued at a sourced VoLL or skipped (PENDING_SOURCE)
  stress frequency      annual results at 13, 6 and 3 stress weeks a year (headline: 13)
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np

from .config import load_scenario
from .economics import annual, load_inputs, plug_settings, rerun, targeted_homes, targeted_run
from .realdata import iex_price_curve
from .reliability import reliability_indices
from .runner import REP_WEEKS_PER_MONTH
from .simulate import stress_and_representative

WEEKS = ("stress", "representative")
LAYOUTS = Path(__file__).resolve().parents[2] / "outputs" / "lv" / "layouts.json"
SUPPLY_KEYS = ("saidi_h", "saifi", "evening_supply_availability_pct", "critical_outage_hours",
               "overload_trips", "feeder_outage_hours", "total_unserved_kwh", "dark_home_hours")


def _with_capacity(sc, capacity_kw: float):
    raw = {**sc.raw, "pilot_feeder": {**sc.raw["pilot_feeder"], "capacity_kw": capacity_kw}}
    return dataclasses.replace(sc, raw=raw)


_run = rerun                                     # the same draws as simulate.py (economics.rerun)


def class_unserved(res, fl, shiftable_share: float, dt: float) -> dict:
    """Unserved energy (kWh, net of rebound) split into homes, enterprises and critical loads."""
    ts = res.ts
    dark = ts["state"].astype(str).str.contains("trip").to_numpy()
    homes = np.where(dark, fl.hh_load.sum(axis=0), ts["curtail_t3"] + ts["lifeline_kw"]).sum() * dt
    ent = np.where(dark, fl.ent_load.sum(axis=0), ts["curtail_t2"]).sum() * dt
    crit = float(ts["tier1_unserved"].sum() * dt)
    # energy served later (rebound) comes off homes and enterprises in proportion to what can shift
    shift_h = float(ts["curtail_t3"].sum() * dt * shiftable_share)
    shift_e = float(ts["curtail_t2"].sum() * dt)
    back = float(res.metrics["gross_unserved_kwh"] - res.metrics["total_unserved_kwh"])
    sh = shift_h / (shift_h + shift_e) if shift_h + shift_e > 0 else 1.0
    return {"homes": float(homes - back * sh), "enterprises": float(ent - back * (1 - sh)), "critical": crit}


def apply_inverters(hh_status: np.ndarray, hh_load: np.ndarray, owners: np.ndarray, inv: dict,
                    dt: float) -> tuple[np.ndarray, float]:
    """Per-home supply record with inverters: a dark step is covered (status 3, lights and fans)
    while the owner's inverter has energy. Returns the new record and the kWh the inverters served."""
    st = hh_status.copy()
    store = np.where(owners, inv["usable_kwh"], 0.0)
    served = 0.0
    for t in range(st.shape[0]):
        dark = (st[t] == 2) & owners
        draw = np.minimum(hh_load[:, t], inv["backup_load_kw"]) * dt
        cover = dark & (store >= draw - 1e-12)
        st[t, cover] = 3
        store[cover] -= draw[cover]
        served += float(draw[cover].sum())
        up = owners & (st[t] != 2) & ~cover
        store[up] = np.minimum(store[up] + inv["recharge_kw"] * dt, inv["usable_kwh"])
    return st, served


def _week_numbers(res, price: np.ndarray, dt: float) -> dict:
    imp = res.ts["import"].to_numpy()
    return {"unserved_kwh": float(res.metrics["total_unserved_kwh"]), "import_kwh": float(imp.sum() * dt),
            "energy_cost_inr": float((imp * price).sum() * dt),
            "battery_discharge_kwh": float(res.metrics["battery_discharge_kwh"]),
            "dark_home_hours": float(res.metrics["dark_home_hours"])}


def _supply(metrics: dict) -> dict:
    return {k: float(metrics[k]) for k in SUPPLY_KEYS if k in metrics}


def simulate(seeds: int = 3, config_path=None) -> dict:
    inputs = load_inputs(config_path)
    alt = load_scenario(config_path).raw["economics"]["alternatives"]
    lay = json.loads(LAYOUTS.read_text(encoding="utf-8"))
    base_kva = lay["layouts"]["A"]["kva_each"] * lay["layouts"]["A"]["transformers"]
    inv = alt["inverter"]
    tp = alt["targeted_plugs"]
    headline_plugs = plug_settings(config_path)["headline"]
    shares = sorted({inv["ownership_share"], *inv["ownership_sensitivity"]})
    per_seed = []
    for i in range(seeds):
        seed = 42 + 100 * i
        res = stress_and_representative(config_path, {"simulation": {"seed": seed}}, verbose=False)
        price = iex_price_curve(load_scenario(config_path, {"simulation": {"seed": seed}}).index)
        target = targeted_homes(res["representative"], tp["min_evening_tier3_kw"], tuple(tp["evening"]))
        owners_rng = np.random.default_rng(seed + 4242)
        order = owners_rng.permutation(res["stress"].feeder_loads.hh_load.shape[0])
        seed_out = {"targeted_share": float(target.mean())}
        for wk in WEEKS:
            w = res[wk]
            sc, dt = w.sc, w.sc.dt_h
            base_kw = sc.feeder["capacity_kw"]
            runs = {v: w.feeder[v] for v in ("baseline", "gridsetu", "battery_only")}
            fl_t = dataclasses.replace(w.feeder_loads, hh_tier3=w.feeder_loads.hh_tier3 * target[:, None])
            fl_h = fl_t if headline_plugs == "targeted" else None     # GridSetu as in the headline business case
            for L in alt["upgrade_layouts"]:
                ly = lay["layouts"][L]
                cap = base_kw * ly["kva_each"] * ly["transformers"] / base_kva
                sc_up = _with_capacity(sc, cap)
                runs[f"upgrade_{L}"] = _run(w, sc_up, "baseline")
                runs[f"gridsetu_and_upgrade_{L}"] = _run(w, sc_up, "gridsetu", fl_h)
            runs["gridsetu_targeted_plugs"] = targeted_run(w, target)
            wk_out = {v: {**_supply(r.metrics), **_week_numbers(r, price, dt)} for v, r in runs.items()}
            # home inverters on the baseline's per-home record
            b = runs["baseline"]
            st0 = b.extra["hh_status"]
            evening = sc.time_mask(*sc.feeder.get("reliability_window", ("17:00", "23:00")))
            for s in shares:
                owners = np.zeros(st0.shape[1], bool)
                owners[order[:round(s * st0.shape[1])]] = True
                st, served = apply_inverters(st0, w.feeder_loads.hh_load, owners, inv, dt)
                ri = reliability_indices(st, dt, evening)
                m = {**wk_out["baseline"], **{k: ri[k] for k in ("saidi_h", "saifi", "evening_supply_availability_pct")},
                     "dark_home_hours": float((st == 2).sum() * dt),
                     "unserved_kwh": wk_out["baseline"]["unserved_kwh"] - served,
                     "total_unserved_kwh": wk_out["baseline"]["total_unserved_kwh"] - served}
                wk_out[f"home_inverters_{round(100 * s)}pct"] = m
            for v in ("baseline", "gridsetu", "gridsetu_targeted_plugs"):
                wk_out[v]["unserved_by_class_kwh"] = class_unserved(runs[v], w.feeder_loads,
                                                                    sc.feeder["shiftable_share_tier3"], dt)
            seed_out[wk] = wk_out
        per_seed.append(seed_out)
    return {"per_seed": per_seed, "inputs": inputs, "alt": alt, "layouts": lay, "shares": shares,
            "headline_plugs": headline_plugs}


def headline_variant(sim: dict) -> tuple[str, dict]:
    """The GridSetu variant and assumptions of the headline business case (economics.json:annual)."""
    a = sim["inputs"]["assumptions"]
    if sim.get("headline_plugs", "all_homes") != "targeted":
        return "gridsetu", a
    share = float(np.mean([s["targeted_share"] for s in sim["per_seed"]]))
    return "gridsetu_targeted_plugs", {**a, "homes_with_tier3_share": share}


def _mean(per_seed: list, wk: str, v: str, k: str) -> float:
    return float(np.mean([s[wk][v][k] for s in per_seed]))


def _weekly(per_seed, v) -> dict:
    keys = ("unserved_kwh", "import_kwh", "energy_cost_inr", "battery_discharge_kwh", "dark_home_hours")
    return {wk: {"x": {k: _mean(per_seed, wk, v, k) for k in keys}} for wk in WEEKS}


def _pair(per_seed, v) -> dict:
    """economics.annual() compares 'baseline' with 'gridsetu'; put variant v in the second slot."""
    b, x = _weekly(per_seed, "baseline"), _weekly(per_seed, v)
    return {wk: {"baseline": b[wk]["x"], "gridsetu": x[wk]["x"]} for wk in WEEKS}


def monthly(per_seed, v) -> dict:
    out = {}
    for k in ("saidi_h", "saifi", "critical_outage_hours", "overload_trips", "dark_home_hours"):
        out[k] = REP_WEEKS_PER_MONTH * _mean(per_seed, "representative", v, k) + _mean(per_seed, "stress", v, k)
    out["evening_supply_availability_pct"] = (REP_WEEKS_PER_MONTH * _mean(per_seed, "representative", v,
                                              "evening_supply_availability_pct")
                                              + _mean(per_seed, "stress", v, "evening_supply_availability_pct")) \
        / (REP_WEEKS_PER_MONTH + 1)
    return {k: round(x, 2) for k, x in out.items()}


def _deltas(per_seed, v, ns: int) -> dict:
    """Annual change against the baseline (baseline minus v; energy cost: v minus baseline)."""
    def yr(x, k):
        return ns * _mean(per_seed, "stress", x, k) + (52 - ns) * _mean(per_seed, "representative", x, k)
    d_dark = yr("baseline", "dark_home_hours") - yr(v, "dark_home_hours")
    d_cost = yr(v, "energy_cost_inr") - yr("baseline", "energy_cost_inr")
    return {"_dark_raw": d_dark, "_cost_raw": d_cost, "home_outage_hours_avoided_per_year": round(d_dark),
            "unserved_avoided_kwh_per_year": round(yr("baseline", "unserved_kwh") - yr(v, "unserved_kwh")),
            "extra_energy_cost_inr_per_year": round(d_cost)}


def _costed(per_seed, v, ns: int, cost: float | None, pending: list[str]) -> dict:
    """Annual cost and rupees per avoided home-outage-hour for variant v against the baseline, defined
    as in economics.annual(): (annual cost + extra energy cost) / home-outage-hours avoided."""
    row = _deltas(per_seed, v, ns)
    d_dark, d_cost = row.pop("_dark_raw"), row.pop("_cost_raw")
    if pending:
        return {**row, "annual_cost_inr": None, "cost_per_avoided_home_outage_hour_inr": None,
                "status": "PENDING_SOURCE", "missing_inputs": pending}
    per_h = (cost + d_cost) / d_dark if d_dark > 0 else None
    return {**row, "annual_cost_inr": round(cost),
            "cost_per_avoided_home_outage_hour_inr": round(per_h, 2) if per_h is not None else None,
            "status": "COMPUTED"}


def build(sim: dict) -> dict:
    ps, a, alt, lay = sim["per_seed"], sim["inputs"]["assumptions"], sim["alt"], sim["layouts"]
    ns = a["stress_weeks_per_year"]
    hv, a_h = headline_variant(sim)
    parts = annual(_pair(ps, hv), a_h)["costs_inr_per_year"]     # what economics.json:annual charges GridSetu
    gs_cost = float(sum(parts.values()))
    parts_all = annual(_pair(ps, "gridsetu"), a)["costs_inr_per_year"]
    up_life = alt.get("upgrade_life_years")

    def upgrade_cost(L):
        capex = alt["upgrade_capex_inr"].get(L)
        missing = [k for k, val in ((f"upgrade_capex_inr.{L}", capex), ("upgrade_life_years", up_life)) if val is None]
        return (None if missing else capex / up_life), missing

    rows = {"baseline": {"label": "Baseline: today's rotational load-shedding, no storage, no demand response",
                         "monthly": monthly(ps, "baseline")}}
    for L in alt["upgrade_layouts"]:
        ly = lay["layouts"][L]
        c, miss = upgrade_cost(L)
        rows[f"upgrade_{L}"] = {
            "label": f"Transformer upgrade only: layout {L} ({ly['transformers']} x {ly['kva_each']:.0f} kVA), no battery",
            "monthly": monthly(ps, f"upgrade_{L}"), **_costed(ps, f"upgrade_{L}", ns, c, miss),
            "lv_peak_snapshot": {k: ly[k] for k in ("min_voltage_pu", "transformer_loading_pu", "loss_pct_of_load")}}
    rows["gridsetu"] = {"label": "GridSetu (current design, smart plugs as in the headline business case)",
                        "monthly": monthly(ps, hv), **_costed(ps, hv, ns, gs_cost, []),
                        "simulated_variant": hv}
    rows["gridsetu_all_homes_plugs"] = {"label": "GridSetu with a smart plug in every home (sensitivity)",
                                        "monthly": monthly(ps, "gridsetu"),
                                        **_costed(ps, "gridsetu", ns, float(sum(parts_all.values())), [])}
    for L in alt["upgrade_layouts"]:
        c, miss = upgrade_cost(L)
        rows[f"gridsetu_and_upgrade_{L}"] = {"label": f"GridSetu and the layout {L} transformer upgrade",
                                             "monthly": monthly(ps, f"gridsetu_and_upgrade_{L}"),
                                             **_costed(ps, f"gridsetu_and_upgrade_{L}", ns,
                                                       None if miss else gs_cost + c, miss)}
    rows["battery_only"] = {"label": "The same battery on a simple local rule, no software",
                            "monthly": monthly(ps, "battery_only"),
                            **_costed(ps, "battery_only", ns, float(parts["battery"]), []),
                            "cost_note": "battery only, at the same benchmark tariff; no plugs, controller or comms"}
    inv = alt["inverter"]
    inv_missing = [k for k in ("price_inr", "life_years") if inv.get(k) is None]
    for s in sim["shares"]:
        v = f"home_inverters_{round(100 * s)}pct"
        c = None if inv_missing else a["homes"] * s * inv["price_inr"] / inv["life_years"]
        rows[v] = {"label": f"Home inverters in {100 * s:.0f}% of homes ({inv['rating_va']} VA, {inv['battery']})",
                   "monthly": monthly(ps, v), **_costed(ps, v, ns, c, [f"inverter.{k}" for k in inv_missing]),
                   "headline_share": s == inv["ownership_share"]}

    # targeted smart plugs: a new scenario next to the all-homes figure
    share = float(np.mean([s["targeted_share"] for s in ps]))
    tp = {**a, "homes_with_tier3_share": share}
    targeted = {"definition": f"a plug only in homes whose evening ({'-'.join(alt['targeted_plugs']['evening'])}) "
                              f"Tier-3 load reaches {alt['targeted_plugs']['min_evening_tier3_kw']} kW in the "
                              "normal week; the feeder is re-simulated with only those homes controllable",
                "homes_with_plug_share": round(share, 3), "homes_with_plug": round(share * a["homes"]),
                "all_homes": {**annual(_pair(ps, "gridsetu"), a), "monthly": monthly(ps, "gridsetu")},
                "targeted": {**annual(_pair(ps, "gridsetu_targeted_plugs"), tp),
                             "monthly": monthly(ps, "gridsetu_targeted_plugs")}}

    # value of lost load by customer class (GridSetu against the baseline)
    voll = alt["voll_inr_per_kwh"]

    def yr_class(v, c):
        return float(np.mean([ns * s["stress"][v]["unserved_by_class_kwh"][c]
                              + (52 - ns) * s["representative"][v]["unserved_by_class_kwh"][c] for s in ps]))
    by_class = {}
    for c in ("homes", "enterprises", "critical"):
        avoided = yr_class("baseline", c) - yr_class(hv, c)
        val = voll.get(c)
        by_class[c] = {"unserved_avoided_kwh_per_year": round(avoided),
                       "voll_inr_per_kwh": val, "source": alt.get("voll_sources", {}).get(c),
                       "value_inr_per_year": round(avoided * val) if val is not None else None,
                       "status": "COMPUTED" if val is not None else "PENDING_SOURCE"}
    gs = rows["gridsetu"]
    cost_total = gs["annual_cost_inr"] + gs["extra_energy_cost_inr_per_year"]
    valued = sum(x["value_inr_per_year"] for x in by_class.values() if x["value_inr_per_year"] is not None)
    illus = voll.get("all_loads_planning_illustration")
    voll_out = {"gridsetu_variant": hv, "by_class": by_class,
                "valued_classes_inr_per_year": valued,
                "valued_classes_benefit_cost_ratio": round(valued / cost_total, 2),
                "note": "classes without a sourced VoLL are left out of the valued total, so it is a lower bound"}
    if illus is not None:
        allv = sum(x["unserved_avoided_kwh_per_year"] for x in by_class.values()) * illus
        voll_out["all_loads_planning_illustration"] = {
            "voll_inr_per_kwh": illus, "source": alt.get("voll_sources", {}).get("all_loads_planning_illustration"),
            "value_inr_per_year": round(allv), "benefit_cost_ratio": round(allv / cost_total, 2),
            "note": "MoP's illustrative planning value applied to every class; not a notified VoLL"}

    about = {"label": "SIMULATION: synthetic data, not field measurement",
             "seeds": len(ps), "baseline_definition": "today's rotational load-shedding by the DISCOM, with no "
                                                      "storage and no demand response on the feeder",
             "month": f"{REP_WEEKS_PER_MONTH} representative weeks + 1 stress week; annual figures use "
                      f"{ns} stress weeks a year as economics.json",
             "upgrade": "baseline operation with layout D/E transformer capacity from outputs/lv/layouts.json, "
                        "converted to kW at today's 300 kW per 315 kVA",
             "battery_only": "cannot answer DISCOM calls (no comms), so rotation switches it off like the baseline",
             "inverters": "lights and fans only, like the lifeline; no help for the clinic, school or pump; "
                          "recharging load not added to the feeder",
             "inverter": inv}
    return {"about": about, "alternatives": rows, "targeted_smart_plugs": targeted, "value_of_lost_load": voll_out}


def stress_frequency(sim: dict) -> dict:
    ps, a, alt = sim["per_seed"], sim["inputs"]["assumptions"], sim["alt"]
    hv, a_h = headline_variant(sim)
    out = {"about": {"label": "SIMULATION", "headline_stress_weeks": a["stress_weeks_per_year"],
                     "gridsetu_variant": hv,
                     "note": "the same weekly results, annualised with fewer stress weeks a year"}, "cases": []}
    for ns in alt["stress_weeks_sensitivity"]:
        a_ns = {**a_h, "stress_weeks_per_year": ns}
        yr = annual(_pair(ps, hv), a_ns)
        saidi = {v: round(ns * _mean(ps, "stress", src, "saidi_h") + (52 - ns) * _mean(ps, "representative", src, "saidi_h"), 1)
                 for v, src in (("baseline", "baseline"), ("gridsetu", hv))}
        out["cases"].append({"stress_weeks_per_year": ns, "saidi_h_per_year": saidi,
                             "unserved_avoided_kwh_per_year": yr["unserved_avoided_kwh_per_year"],
                             "home_outage_hours_avoided_per_year": yr.get("home_outage_hours_avoided_per_year"),
                             "cost_per_avoided_home_outage_hour_inr": yr.get("cost_per_avoided_home_outage_hour_inr"),
                             "breakeven_value_inr_per_kwh": yr["breakeven_value_inr_per_kwh"],
                             "benefit_cost_ratio_diesel": yr["at_reference_values"]["diesel_backup"]["benefit_cost_ratio"]})
    return out


def run_study(out_dir: str | Path = "outputs/economics", config_path=None, seeds: int = 3) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sim = simulate(seeds, config_path)
    res = build(sim)
    sf = stress_frequency(sim)
    (out / "alternatives.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    (out / "stress_frequency.json").write_text(json.dumps(sf, indent=2), encoding="utf-8")
    return {"alternatives": res, "stress_frequency": sf}
