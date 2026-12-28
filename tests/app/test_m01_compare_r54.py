"""Check the independent event reconstruction without a motor solve."""

import shutil

import numpy as np
import pytest

from examples.converter.r14.bridge import bridge, step
from examples.converter.r53.control import compile_bridge
from examples.converter.r54.pilot import crossing
from examples.converter.r54.replay import CASE, command, enabled, expected, recorded


def test_regression():
    assert CASE.event and CASE.comparator and CASE.single
    assert CASE.counts == 4096 and CASE.limit == pytest.approx(125.29)
    assert CASE.ctrl == 20000 and CASE.rpm == 18961.8
    assert enabled(0).tolist() == [False, True, True, False]
    assert crossing([3], [124.29], [126.29], 0, 10000) == (5200, 0)
    assert crossing([1], [125.29], [123.29], 0, 10000) == (5600, 0)


@pytest.mark.skipif(not shutil.which("gcc"), reason="compiler required")
@pytest.mark.parametrize("dt", [50, 100])
def test_hysteresis_delay_and_encoder_edges(dt, tmp_path):
    lib = bridge(tmp_path)
    lib.init(dt * 1e-9, 0)
    ns = np.arange(0, 180000, dt)
    amps = np.zeros((len(ns), 4))
    amps[:, 1] = np.interp(ns, [0, 4000, 6000, 8000], [0, 126, 125, 124])
    d = -np.ones(4)
    duty = []
    gates = []
    for t, i, on in zip(ns, amps, enabled(ns), strict=True):
        d = command(on, i, d)
        duty.append(d)
        g, _ = step(lib, t * 1e-9, d)
        gates.append(g)
    g = recorded(compile_bridge(tmp_path), dt, amps)
    assert np.array_equal(g, gates)
    assert g[5000 // dt, 1] == 1 and g[9000 // dt, 1] == 3
    edges = expected(dt, np.array(duty), amps)
    actual = np.argwhere(g != np.vstack((np.zeros(4), g[:-1])))
    for (j, k), (t, p, b) in zip(actual, edges, strict=True):
        assert k == p and g[j, k] == b and 0 <= ns[j] - t <= dt
