import numpy as np
import pytest

from examples.converter.r43 import plan
from examples.converter.r43.surface import inverse, models, state
from examples.converter.static_batch import authorize


@pytest.mark.parametrize("fn", [state, inverse])
def test_interior_derivatives(fn):
    pair = models()
    for q in plan.PLAN["states"]:
        t = q["theta"]
        i = np.array(q["amps"])
        s = fn(pair, t, i)
        eps = 1e-7
        nm = (fn(pair, t + eps, i)["joule"] - fn(pair, t - eps, i)["joule"]) / (2 * eps)
        assert abs(nm - s["nm"]) < 1e-5
        for k, d in enumerate(np.eye(4) * 1e-4):
            plus, minus = fn(pair, t, i + d), fn(pair, t, i - d)
            assert abs((plus["joule"] - minus["joule"]) / 2e-4 - s["psi"][k]) < 1e-7
            assert max(abs((plus["psi"] - minus["psi"]) / 2e-4 - s["h"][:, k])) < 1e-7


def test_same_endpoints():
    pair = models()
    for q in plan.PLAN["states"]:
        t = q["theta"]
        for m, a in zip(pair, (t - np.pi / 3, t), strict=True):
            i = m.u(a)
            p = m.state(a / plan.STEP, i)
            y = state(pair, t, i)
            for key, val in p.items():
                np.testing.assert_allclose(y[key], val, rtol=1e-10, atol=1e-10)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)


def test_one_sided_torque_at_shared_knot():
    pair = models()
    t = 1325e-6 * plan.RATE * plan.STEP
    i = (pair[0].u(t - np.pi / 3) + pair[1].u(t)) / 2
    for f in (state, inverse):
        mid = f(pair, t, i)
        for h in (-1e-7, 1e-7):
            torque = (
                -3 * mid["joule"]
                + 4 * f(pair, t + h, i)["joule"]
                - f(pair, t + 2 * h, i)["joule"]
            ) / (2 * h)
            assert abs(torque - mid["nm"]) < 1e-5
