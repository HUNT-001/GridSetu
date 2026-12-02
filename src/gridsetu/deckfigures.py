"""The figures the deck and the form quote, written out from the numbers registry.

    python -m gridsetu deck-figures          # writes docs/FIGURES_FOR_DECK.md from outputs/numbers.json

Each entry is a registry key and a one-line meaning; the value is the registry's ``display``, so
the document never holds a hand-typed number. CI checks the document against numbers.json
(``DOC_FIGURES``), and a test checks it is exactly what this script writes.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "FIGURES_FOR_DECK.md"

# (group title, [(key, meaning)])
GROUPS: list[tuple[str, list[tuple[str, str]]]] = [
    ("Headline", [
        ("pilot.baseline.critical_outage_h", "Clinic, school and pump without power per month, today (baseline)"),
        ("pilot.gridsetu.critical_outage_h", "Clinic, school and pump without power per month, with GridSetu"),
        ("reliability.baseline.saidi_h", "SAIDI: hours without supply per home per month, baseline"),
        ("reliability.gridsetu.saidi_h", "SAIDI: hours without supply per home per month, with GridSetu"),
        ("economics.cost_per_home_month", "GridSetu's cost per home per month (battery, smart plugs, controller)"),
        ("ownership.per_home_month", "Whole cost per home per month including the local operator"),
        ("pilot.change.evening_unserved_kwh", "Change in evening-ramp (17:30 to 19:30) unserved energy"),
        ("pilot.gridsetu.overload_trips", "Transformer overload trips per month with GridSetu"),
        ("pilot.baseline.overload_trips", "Transformer overload trips per month, baseline"),
    ]),
    ("Reliability", [
        ("reliability.baseline.saifi", "SAIFI: interruptions per home per month, baseline"),
        ("reliability.gridsetu.saifi", "SAIFI: interruptions per home per month, with GridSetu"),
        ("reliability.baseline.evening_availability_pct", "Share of home-hours supplied 17:00 to 23:00, baseline"),
        ("reliability.gridsetu.evening_availability_pct", "Share of home-hours supplied 17:00 to 23:00, with GridSetu"),
        ("reliability.baseline.saidi_h_per_year", "SAIDI per home per year, baseline (12 headline months)"),
        ("reliability.gridsetu.saidi_h_per_year", "SAIDI per home per year, with GridSetu (12 headline months)"),
        ("pilot.baseline.evening_unserved_kwh", "Evening-ramp unserved energy per month, baseline"),
        ("pilot.gridsetu.evening_unserved_kwh", "Evening-ramp unserved energy per month, with GridSetu"),
        ("pilot.baseline.dark_home_hours", "Home-hours fully dark per month, baseline"),
        ("pilot.gridsetu.dark_home_hours", "Home-hours fully dark per month, with GridSetu"),
        ("pilot.gridsetu.lifeline_home_hours", "Home-hours on the 200 W lifeline instead of dark, per month"),
        ("pilot.change.peak_import_kw", "Change in the feeder's peak draw from the grid"),
        ("reliability.coordinated.saidi_h", "SAIDI per home per month when the DISCOM coordinates the city's feeders"),
        ("fairness.homes_sharing", "Homes that shared the Tier-3 pauses in the stress week"),
        ("fairness.max_hours_per_home", "Most any home was paused in the stress week"),
        ("fairness.gini", "Gini coefficient of pause hours among paused homes (0 = equal)"),
        ("fairness.overrides_honoured", "Resident overrides in the stress week, all honoured"),
        ("comms_60pct_loss.critical_outage_h", "Critical-load outage in the stress week with 60% of control messages lost"),
        ("bounded_calls.met_pct", "DISCOM call evenings met when calls stay within the day-ahead offer"),
        ("bounded_calls.call_confidence_observed_pct", "Observed hit rate of the stated 90% call confidence"),
    ]),
    ("Alternatives", [
        ("alt.upgrade_D.saidi_h", "SAIDI per home per month with a transformer upgrade (layout D), no battery"),
        ("alt.upgrade_D.critical_outage_h", "Critical-load outage per month with the upgrade alone"),
        ("alt.battery_only.saidi_h", "SAIDI per home per month with the same battery on a simple rule, no software"),
        ("alt.battery_only.annual_cost_lakh", "Annual cost of the battery alone"),
        ("alt.battery_only.cost_per_avoided_home_outage_hour", "Cost per avoided home-outage-hour, battery alone"),
        ("alt.gridsetu.annual_cost_lakh", "Annual cost of GridSetu (targeted smart plugs)"),
        ("alt.gridsetu.cost_per_avoided_home_outage_hour", "Cost per avoided home-outage-hour, GridSetu"),
        ("alt.gridsetu_all_homes_plugs.cost_per_avoided_home_outage_hour",
         "Cost per avoided home-outage-hour, GridSetu with a plug in every home (sensitivity)"),
        ("alt.home_inverters_30pct.saidi_h", "SAIDI per home per month if 30% of homes own an inverter (ASSUMED share)"),
        ("alt.home_inverters_30pct.critical_outage_h", "Critical-load outage per month with home inverters"),
        ("targeted_plugs.homes", "Homes that get a smart plug: evening Tier-3 load of 0.3 kW or more"),
        ("targeted_plugs.targeted.saidi_h", "SAIDI with targeted plugs (re-simulated)"),
        ("targeted_plugs.all_homes.saidi_h", "SAIDI with a plug in every home"),
    ]),
    ("Economics", [
        ("economics.total_cost_lakh", "Total annual cost for one feeder"),
        ("economics.cost_battery_lakh", "Battery: 2025 benchmark tariff, doubled for community scale"),
        ("economics.cost_smart_plugs_lakh", "Smart plugs for the targeted homes, over their life"),
        ("economics.cost_controller_comms_lakh", "Edge controller and communications"),
        ("economics.extra_energy_cost_lakh", "Extra energy bought at IEX prices for the outages avoided"),
        ("economics.unserved_avoided_kwh", "Outage avoided per year"),
        ("economics.breakeven_inr_per_kwh", "Break-even value of an avoided outage kWh"),
        ("economics.bcr_iex_ceiling", "Benefit ÷ cost with avoided outage valued at the IEX ceiling"),
        ("economics.bcr_diesel_backup", "Benefit ÷ cost with avoided outage valued at diesel-backup cost"),
        ("economics.cost_per_avoided_home_outage_hour", "Cost per household-hour of outage avoided"),
        ("economics.all_homes_plugs.cost_per_home_month", "Cost per home per month with a plug in every home (sensitivity)"),
        ("economics.all_homes_plugs.breakeven_inr_per_kwh", "Break-even with a plug in every home (sensitivity)"),
        ("voll.homes.value_lakh", "Outages avoided for homes, valued at the Delhi household VoLL, per year"),
        ("voll.valued_bcr", "Benefit ÷ cost counting homes only, at that VoLL"),
        ("ownership.discom_fee_lakh", "Availability fee the DISCOM pays the local operator, per year"),
        ("ownership.plug_grant_lakh", "One-off grant for the smart plugs (state scheme or CSR)"),
        ("ownership.discom_net_lakh", "DISCOM's net cost per year after deferral and loss savings"),
        ("ownership.discom_net_per_kwh", "DISCOM's net cost per kWh of outage avoided"),
        ("ownership.tn_free_power_per_home_month", "Tamil Nadu's 2026 free-power increase, per benefiting home per month"),
        ("stress_freq.3.breakeven_inr_per_kwh", "Break-even if there are only 3 stress weeks a year"),
    ]),
    ("Power-system studies", [
        ("lv.stress.baseline.peak_transformer_loading_pu", "Peak distribution-transformer loading, stress week, baseline"),
        ("lv.stress.gridsetu.peak_transformer_loading_pu", "Peak distribution-transformer loading, stress week, GridSetu"),
        ("lv.stress.baseline.min_voltage_pu", "Lowest LV bus voltage in the stress week, baseline"),
        ("lv.stress.baseline.max_hotspot_c", "Transformer hot-spot peak, stress week, baseline (IEC 60076-7)"),
        ("lv.stress.gridsetu.max_hotspot_c", "Transformer hot-spot peak, stress week, GridSetu"),
        ("lv.stress.baseline.technical_loss_pct", "LV technical losses, stress week, baseline"),
        ("lv.stress.gridsetu_distributed.technical_loss_pct", "LV technical losses with the battery split across circuits"),
        ("power_flow.v_33kv_range_pu", "33 kV substation bus voltages over the stress week"),
        ("power_flow.max_220kv_line_loading_pct", "Highest 220 kV line loading in the stress week"),
        ("wams.B_baseline.nadir_hz", "Frequency nadir when the city islands from the national grid (WAMS case B)"),
        ("island.unserved_kwh_change", "Isolated microgrid: unserved kWh per week, legacy control to GridSetu"),
        ("faults.island_fault_a", "Fault current when the critical loads run as an island"),
        ("faults.located_pct", "Faults located on the right bus"),
        ("fleet.feeders_overloaded", "Feeders in the 20-feeder fleet whose transformer is overloaded"),
        ("fleet.stress.home_hours_dark_change", "Change in dark home-hours, stress week, from no batteries to GridSetu on all 20 feeders"),
        ("uc.gas_starts", "Gas-unit starts in the stress week (unit commitment)"),
        ("uc.shed_uc_mwh", "Load shed by the mixed-integer schedule against the linear market"),
        ("planning.reserve_margin_at_peak_pct", "City reserve margin at the stress-week peak"),
        ("forecast.coverage_q10_q90_pct", "Net-load forecast: share of actuals inside the q10 to q90 band (nominal 80%)"),
    ]),
]

KEYS = [k for _, rows in GROUPS for k, _ in rows]


def render(figures: dict) -> str:
    out = ["# Figures for the deck and the form", "",
           "Generated by `python -m gridsetu deck-figures` from `outputs/numbers.json`. Do not edit by hand: "
           "change the model or the meanings in `src/gridsetu/deckfigures.py` and run it again. CI checks this "
           "file against the registry.", "",
           "Every figure is a **simulation result on synthetic data** unless its meaning says otherwise. Quote "
           "the value exactly as written here, and label it as simulation in the deck and the form.", ""]
    for title, rows in GROUPS:
        out += [f"## {title}", "", "| Figure | Value | Registry key |", "|---|--:|---|"]
        for key, meaning in rows:
            f = figures[key]
            out.append(f"| {meaning} | {f['display']} | `{key}` |")
        out.append("")
    return "\n".join(out)


def write(out_dir: str | Path = ROOT / "outputs", doc: Path = DOC) -> Path:
    figures = json.loads((Path(out_dir) / "numbers.json").read_text(encoding="utf-8"))["figures"]
    missing = [k for k in KEYS if k not in figures]
    if missing:
        raise SystemExit(f"not in numbers.json: {', '.join(missing)}")
    doc.write_text(render(figures), encoding="utf-8", newline="\n")
    return doc
