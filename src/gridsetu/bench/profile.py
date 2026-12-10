"""Bench schedule and EMULATED rooftop solar.

Solar is not wired on the bench. The controller subtracts the simulator's rooftop+community
solar for the peak day (stress week, 17 Sep), scaled 1:1000, from the measured feeder power and
labels it EMULATED. After 18:00 it is zero, so every evening decision rests on measurements alone.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .config import PROFILE, SCALE_TIME, START_HOUR

ROOT = Path(__file__).resolve().parents[3]
SIM_CSV = ROOT / "outputs" / "tables" / "feeder_timeseries_stress_baseline.csv"
PEAK_DAY = "2026-09-17"
# Fallback if the table is absent: hourly kW from the same run, 15:00..24:00 (SIM, stress week peak day)
_FALLBACK_KW = [67.3, 42.4, 22.9, 1.3, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def _solar_hourly_kw() -> list[float]:
    try:
        import pandas as pd

        df = pd.read_csv(SIM_CSV, index_col=0, parse_dates=True)
        hourly = df.loc[PEAK_DAY, "solar_avail"].resample("1h").first()
        return [float(hourly.get(pd.Timestamp(f"{PEAK_DAY} {h:02d}:00"), 0.0)) for h in range(15, 24)] + [0.0]
    except Exception:
        return list(_FALLBACK_KW)


_SOLAR = None


def solar_w(t_bench: float) -> float:
    """EMULATED solar in bench watts at bench time t (linear between hourly means)."""
    global _SOLAR
    if _SOLAR is None:
        _SOLAR = np.array(_solar_hourly_kw())        # kW on the feeder == W on the bench
    h = t_bench * SCALE_TIME / 3600.0                 # hours after 15:00
    return float(np.interp(h, np.arange(len(_SOLAR)), _SOLAR))


def lamps_on(t_bench: float) -> set[str]:
    """Profile lamps the harness has switched on at bench time t."""
    return {lamp for t_on, t_off, lamp in PROFILE if t_on <= t_bench < t_off}


def sim_hour(t_bench: float) -> float:
    return START_HOUR + t_bench * SCALE_TIME / 3600.0
