import pytest

from examples.converter.r24 import plan
from examples.converter.static_batch import authorize


def test_selection_and_rejection():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    with pytest.raises(ValueError, match="time"):
        list(plan.select([], {"extinction_ns": 100}))
    d = plan.read(plan.BASE / "m01-r23/result-50.json")
    b, r, a, p, f, e = plan.PLAN["states"]
    assert b["amps"][1] == d["peak_a"][1]
    assert r["ns"] < d["extinction_ns"] < a["ns"]
    assert p["amps"][3] == d["peak_a"][3] and f["ns"] != p["ns"]
    assert e["amps"] == d["snapshots"][-1]["amps"]
