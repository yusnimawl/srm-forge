import numpy as np
import pytest

from examples.converter.r14.bridge import bridge
from examples.converter.r28 import plan
from examples.converter.r28.run import verify
from examples.converter.static_batch import authorize


def test_registered_gate_edges(tmp_path):
    assert plan.digest(plan.generate()) == plan.digest(plan.PLAN)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    schedule = plan.gate_schedule(bridge(tmp_path))
    assert [x["end"] for x in schedule] == [225200, 225600, 247350, 253500, 275000]
    assert schedule[3]["gates"] == [3, 0, 0, 1]
    assert schedule[3]["v"] == [293, -297, -297, -2]
    steps = list(plan.cut(schedule, 10000))
    assert len(steps) == 9 and max(row["end"] - row["start"] for row in steps) <= 10000
    with pytest.raises(ValueError, match="sequence"):
        list(plan.cut(schedule[1:], 10000))


def test_implicit_copper_drop():
    t, extra = plan.target(
        {"psi": [0.04] * 4, "amps": [50.0] * 4},
        {"start": 125000, "end": 135000, "v": [293, -297, -2, 0]},
    )
    np.testing.assert_allclose(
        t - extra * 60, 0.04 + 1e-5 * (np.array([293, -297, -2, 0]) - 55 * plan.R)
    )


def test_reject_nonreciprocal_and_bad_diode():
    H = np.eye(4) * 0.001
    d = {
        "physical": {"h": H, "psi": [0.01, 0, 0, 0], "energy": 0.05, "coenergy": 0.05},
        "amps": [10, 0, 0, 0],
        "psi": [0.01, 0, 0, 0],
        "target": [0.01, -0.001, 0, 0],
        "active": [True, False, False, False],
        "extra": 0,
        "gap": [0, 0.001, 0, 0],
        "conducting": [[0.001]],
        "pivots": [0.001],
        "field_residual": 0.0,
        "delta": 0.0,
    }
    verify(d)
    with pytest.raises(ValueError, match="complementarity"):
        verify({**d, "target": [0.01, 0.001, 0, 0]})
    H[1, 0] = 1e-6
    with pytest.raises(ValueError, match="incremental"):
        verify(d)
