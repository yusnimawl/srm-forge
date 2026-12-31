import numpy as np
import pytest

from examples.converter.r34 import plan
from examples.converter.static_batch import authorize


def test_registered_events():
    states = plan.PLAN["states"]
    assert [r["ns"] for r in states] == [
        628100,
        627000,
        630600,
        335600,
        475200,
        600600,
        728000,
        562800,
        752600,
    ]
    measured = plan.read(plan.BASE / "m01-r33/rejected.json")
    assert states[0]["amps"] == measured["amps"]
    summary = plan.read(plan.BASE / "m01-r33/result-200.json")
    model = plan.chart()
    for j, r in enumerate(states[3:7]):
        assert r["amps"][j] == summary["peak_a"][j]
    for q in states:
        p = model.state(q["tick"], np.array(q["amps"]))
        for k in p:
            np.testing.assert_allclose(p[k], q["prediction"][k], atol=1e-9)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
