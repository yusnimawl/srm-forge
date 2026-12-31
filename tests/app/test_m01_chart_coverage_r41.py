import numpy as np

from examples.converter.r33.replay import command
from examples.converter.r41.coverage import CFG, GRID, R, check, contradictions, mask
from examples.converter.r41.sections import build, chart, separation


def test_actual_mask_and_own_windows():
    ts = np.arange(25000, 1375000, 12500)
    expected = [command(t * 1e-9, np.zeros(4), np.zeros(4), CFG)[0] >= 0 for t in ts]
    np.testing.assert_array_equal(mask(ts), expected)
    l = build()[0]
    r = chart()
    assert not check(l, 275000, 0, 0)["excluded"]
    assert not check(r, 825000, 0, 0)["excluded"]
    assert separation(l, r) > 14


def test_conducting_versus_blocked():
    t = np.arange(4) * GRID
    amps = np.full((4, 4), 10.0)
    v = np.zeros((3, 4), bool)
    age = t[:-1] + 1000
    link = np.broadcast_to((-297 - R * 10) * t[:, None] * 1e-9, amps.shape).copy()
    assert abs(contradictions(t, v, age, amps, amps, link, link)).max() < 1e-15
    link[2:] += 0.001
    assert contradictions(t, v, age, amps, amps, link, link).max() >= 0.00099
    assert contradictions(t, v, age, amps * 0, amps, link, link).max() < 1e-15
