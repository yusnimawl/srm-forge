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


def test_pack_variable_conduction():
    from examples.converter.r47_retry import dense

    rows = [
        {"amps": [0, 1, 1, 0], "conducting": np.eye(2), "pivots": [1, 2]},
        {"amps": [0, 0, 0, 2], "conducting": np.eye(1), "pivots": [3]},
    ]
    d = dense(rows)
    np.testing.assert_array_equal(d["pivots"], [[0, 1, 2, 0], [0, 0, 0, 3]])
    np.testing.assert_array_equal(d["conducting"][0], np.diag([0, 1, 1, 0]))
    assert all(x.dtype != object for x in d.values())


def test_clock_and_measured_cost_gate():
    from examples.converter.r47_report import (
        CHARGED,
        clock_risk,
        forecast,
        grid,
        timings,
        windows,
    )

    assert CHARGED == pytest.approx(4176.862673436098)
    cases = list(clock_risk(32))
    assert all(x["first_bins"] == x["second_bins"] == 20 for x in cases)
    assert [x["net_change_enabled_samples"] for x in cases] == [-3, -4, 6, 3]
    replay = list(grid())
    assert [x["within_100ns"] for x in replay] == [False, True, True]
    assert max(x["distance_A"] for x in replay) < 1.27
    t = list(timings())
    assert (
        len(t) == 69
        and max(x["max_mWb"] for x in t) < 1
        and max(x["torque_W"] for x in t) < 250
    )
    costs = list(forecast(t, replay))
    rows = {(r["window"], r["rates"]): r for r in windows(costs)}
    assert rows[32, "loaded"]["total_s"] < 180000
    assert rows[32, "stress"]["with_repairs_s"] > 180000
    assert rows[42, "loaded"]["without_reserve_s"] > 180000


def test_replay_only_isolation():
    from examples.converter.r47_retry import authorize

    with pytest.raises(ValueError, match="no test dispatch"):
        authorize({}, None)
