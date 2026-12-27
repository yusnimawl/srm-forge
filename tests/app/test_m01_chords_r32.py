import math

import numpy as np
import pytest

from examples.converter.r32 import plan
from examples.converter.r32.envelope import controls
from examples.converter.static_batch import authorize


def test_full_extension_and_guards():
    m = plan.chart()
    assert len(m.x) == 75 and len(plan.PLAN["states"]) == 74
    assert min(m.bound()) > 1
    for q in plan.PLAN["states"]:
        p = m.state(q["tick"], np.array(q["amps"]))
        for k in p:
            np.testing.assert_allclose(p[k], q["prediction"][k], rtol=1e-8, atol=1e-9)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)


def test_chord_polynomial():
    m = plan.chart()
    for j in (0, 1, 11, 20, 40, 64, 73):
        a, b = m.x[j : j + 2]
        x, y = m.u(a), m.u(b)
        c = controls(m, j, x, y)
        n = len(c) - 1
        for t in [0.15, 0.5, 0.9]:
            v = sum(
                math.comb(n, k) * (1 - t) ** (n - k) * t**k * ck
                for k, ck in enumerate(c)
            )
            s = m.state((a + t * (b - a)) / plan.STEP, x + t * (y - x))
            assert c.min() - 1e-9 <= v <= c.max() + 1e-9
            np.testing.assert_allclose(v, s["nm"], atol=1e-8)
