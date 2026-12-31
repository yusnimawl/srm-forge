import numpy as np
import pytest

from examples.converter.r45.rebuild import clocks, history, price
from examples.converter.r45.transfer import blend, closest, split


def test_blend_derivatives_and_anchor():
    r, ends, _ = next(split())
    x = np.array(r["amps"])
    w, p, h = blend(ends, x)
    assert w > 0
    for direction in np.eye(4):
        a, b, _ = blend(ends, x + 1e-20j * direction)
        np.testing.assert_allclose(a.imag / 1e-20, p @ direction, atol=1e-11)
        np.testing.assert_allclose(b.imag / 1e-20, h @ direction, atol=1e-11)
    for u, w, p, h in ends:
        v, g, G = blend(ends, u)
        assert v == w
        np.testing.assert_array_equal(p, g)
        np.testing.assert_array_equal(h, G)


def test_no_segment_extension():
    ends = [(np.array([v, 0.0]),) for v in range(3)]
    assert closest(ends, np.array([3.0, 0.0])) is None


def test_price_and_reuse():
    gap, period = clocks()
    assert period == 94809 and gap == pytest.approx(102.047274)
    assert next(price())["equivalent_pitches"] == pytest.approx(256)
    rows = [history(*s) for s in split()]
    same = [r for r in rows if r["same_masks"]]
    assert len(rows) == 73 and len(same) == 40
    assert min(r["distance_A"] for r in same) > 2.54
