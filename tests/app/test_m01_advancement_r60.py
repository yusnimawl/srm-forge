from unittest.mock import patch

import numpy as np
import pytest

from examples.converter.r60.run import ADVANCE, ORIGINAL, SWITCH, old, reference


@pytest.mark.parametrize("dt", [50, 100])
def test_live_handover_reproduces_both_commands(tmp_path, dt):
    from examples.converter.r54 import replay as c

    lib = old.compile_bridge(tmp_path)
    k = SWITCH // dt
    i = np.zeros((k + 400000 // dt, 4))
    g = reference(lib, dt, i)
    baseline = c.recorded(lib, dt, i)
    with patch.object(c, "CASE", ADVANCE):
        new = c.recorded(lib, dt, i)
    assert np.array_equal(g[:k], baseline[:k])
    assert np.array_equal(g[k:], new[k:])
    assert np.count_nonzero(g[k:] != baseline[k:]) > 0
    i[k - 1, 0] = ORIGINAL.limit
    with pytest.raises(ValueError, match="handover"):
        reference(lib, dt, i)


def test_tied_gate_edges_preserve_each_ideal_time_and_energy_check():
    from examples.converter.r48 import windows
    from examples.converter.r60.edges import measure

    g = np.array([[0] * 4, [1, 3, 0, 0], [1, 3, 0, 0]])
    v = np.choose(g, [-297, -2, 0, 293])
    z = np.zeros_like(g)
    a = np.zeros(3)
    t = {
        "gates": g,
        "voltage": v,
        "prior_gates": z[0],
        "ns": np.array([100, 200, 300]),
        "expected": np.array([[15.0, 1, 3], [70.0, 0, 1]]),
        "amps": z,
        "prior_amps": z,
        "flux": z,
        "prior_flux": z,
        "nm": a,
        "prior_nm": a,
        "stored_j": np.array([0, 0, 1]),
        "prior_stored_j": a,
    }
    assert not windows.measure([t], 0, 300)["checks"]["gate_sequence"]
    result = measure([t], 0, 300)
    assert result["checks"] == {
        "bridge": True,
        "energy": False,
        "gate_sequence": True,
        "timing": True,
    }
    assert result["gates"]["errors_ns"] == [30, 85]
    assert measure([t], 101, 300)["gates"]["errors_ns"] == []


@pytest.mark.parametrize(
    "bad",
    [
        [[10, 0, 1]],
        [[10, 1, 3], [15, 1, 1]],
        [[10, 1, 3], [15, 0, 3]],
        [[10, 1, 3], [110, 0, 1]],
        [[-1, 1, 3], [15, 0, 1]],
        [[10, 2, 3], [15, 0, 1]],
    ],
)
def test_ties_do_not_excuse_bad_edges(bad):
    from examples.converter.r60.edges import match

    with pytest.raises(ValueError):
        match([[100, 0, 1], [100, 1, 3]], bad, 100)


def test_no_reordering_across_ticks():
    from examples.converter.r60.edges import match

    with pytest.raises(ValueError, match="edge sequence"):
        match([[100, 0, 1], [200, 1, 3]], [[90, 1, 3], [95, 0, 1]], 100)
