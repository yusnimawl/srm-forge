import numpy as np
import pytest

from examples.converter.r22 import plan
from examples.converter.static_batch import authorize


def test_join_and_angle_derivatives():
    m = plan.Startup()
    t = m.x[0] / plan.STEP
    for i in (np.array([0, 0.35, 1.8, 2.4]), np.array([0, 0.33, 1.7, 2.18])):
        p = m.state(t, i)
        for k, v in m.zero.state(t, i).items():
            np.testing.assert_allclose(p[k], v, atol=1e-12)
    for _, t, i in plan.probes(m):
        p = m.state(t, i)
        h = 1e-5
        dw = m.state(t + h, i)["joule"] - m.state(t - h, i)["joule"]
        assert dw / (2 * h * plan.STEP) == pytest.approx(p["nm"], abs=1e-5)
        assert m.state(t, np.zeros(4))["nm"] == 0
        for j, e in enumerate(np.eye(4) * h):
            a, b = m.state(t, i + e), m.state(t, i - e)
            assert (a["joule"] - b["joule"]) / (2 * h) == pytest.approx(
                p["psi"][j], abs=1e-7
            )
            np.testing.assert_allclose(
                (a["psi"] - b["psi"]) / (2 * h), p["h"][j], atol=1e-7
            )


def test_limits():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    m = plan.Startup()
    assert min(m.bound()) > 541
    for t in (29.0, 89.0):
        with pytest.raises(ValueError):
            m.state(t, np.ones(4))
