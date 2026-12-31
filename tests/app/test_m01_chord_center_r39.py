import numpy as np
import pytest

from examples.converter.r39 import plan
from examples.converter.static_batch import authorize


def test_voltage_corners_and_unchanged_knots():
    m = plan.chart()
    old = plan.chart(False)
    assert min(m.bound()) > 1
    for a in m.x[1:-1]:
        i = m.u(a) + [0.1, 0.3, 0.2, 0.1]
        expected = old.state(a / plan.STEP, i)
        for s in (-1, 1):
            actual = m.state((a + s * 1e-12) / plan.STEP, i)
            for key in expected:
                np.testing.assert_allclose(
                    actual[key], expected[key], atol=2e-7, rtol=1e-8
                )


def test_two_predictions_per_fresh_angle():
    m = plan.chart()
    prev = plan.chart(False)
    for q, a, b in zip(plan.PLAN["states"], m.x[:-1], m.x[1:], strict=True):
        t = q["theta"]
        assert a < t < b
        np.testing.assert_allclose(m.u(t), (m.u(a) + m.u(b)) / 2, atol=1e-10)
        for name, model in [("other", prev), ("prediction", m)]:
            p = model.state(q["tick"], np.array(q["amps"]))
            for k in p:
                np.testing.assert_allclose(p[k], q[name][k], atol=1e-9)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
