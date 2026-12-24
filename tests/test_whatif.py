"""The hosted what-ifs must agree with the headline and cover every setting on offer."""
import json
from itertools import product
from pathlib import Path

import pytest

from gridsetu.whatif import DEFAULT, OPTIONS, key

OUT = Path(__file__).resolve().parents[1] / "outputs"


def test_every_offered_setting_was_run():
    d = json.loads((OUT / "whatif" / "whatif.json").read_text(encoding="utf-8"))
    assert d["options"] == OPTIONS and d["default"] == DEFAULT
    assert set(d["cases"]) == {key(dict(zip(OPTIONS, c))) for c in product(*OPTIONS.values())}


def test_default_setting_is_the_headline():
    d = json.loads((OUT / "whatif" / "whatif.json").read_text(encoding="utf-8"))["cases"][key(DEFAULT)]
    head = json.loads((OUT / "results.json").read_text(encoding="utf-8"))["pilot_feeder_monthly"]
    for v in ("baseline", "gridsetu"):
        for k in ("saidi_h", "critical_outage_hours", "overload_trips", "total_unserved_kwh"):
            assert d[v][k] == pytest.approx(head[v][k]["mean"], rel=0.02, abs=0.05)
