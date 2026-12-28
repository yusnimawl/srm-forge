import numpy as np
import pytest

from examples.converter.r14.bridge import bridge
from examples.converter.r31.plan import STEP, schedule
from examples.converter.r47 import plan, run
from examples.converter.r47.model import chart, freeze
from examples.converter.r47.plan import Shifted, prefix


def test_shifted_clock_and_delay(tmp_path):
    lib = Shifted(bridge(tmp_path))
    start, u, _ = prefix(lib, 50)
    rows = schedule(lib, u, start["end"])
    assert [r["gates"] for r in rows] == [[0] * 4, [0, 3, 3, 0]]
    assert rows[1]["start"] == 50600
    with pytest.raises(ValueError, match="no test dispatch"):
        run.authorize(plan, {}, None)


def test_cell_freeze_and_radius():
    h = 0.001 * np.eye(4)
    fields = []
    for j in range(1, 4):
        i = np.array([0.0, j, j, 0.0])
        fields.append(
            {
                "theta": (20 + j) * STEP,
                "amps": i,
                "mixed": i * 0,
                "physical": {
                    "h": h,
                    "psi": h @ i,
                    "coenergy": i @ h @ i / 2,
                    "vw": 0.0,
                },
            }
        )
    m = chart(fields)
    assert len(freeze(m)) == 3
    with pytest.raises(ValueError, match="radius"):
        m.state(22, m.u(22 * STEP) + np.array([1.271, 0, 0, 0]))
