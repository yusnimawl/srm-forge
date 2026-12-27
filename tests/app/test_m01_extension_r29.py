import numpy as np
import pytest

from examples.converter.r22.model import Startup
from examples.converter.r29 import plan
from examples.converter.static_batch import authorize


def test_joint_continuity_off_center():
    left = Startup()
    right = plan.build()
    assert left.x[-1] == right.x[0]
    t = right.x[0]
    for d in np.eye(4) * 0.5:
        i = right.u(t) + d
        a = left.state(t / plan.STEP, i)
        b = right.state(t / plan.STEP, i)
        for key in ("joule", "psi", "h", "nm"):
            np.testing.assert_allclose(a[key], b[key], rtol=1e-11, atol=1e-11)
    np.testing.assert_allclose(left.H(t, 1), right.H(t, 1), atol=1e-11)
    assert min(right.bound()) > 1


def test_fixed_current_derivative_and_prediction():
    model = plan.build()
    for q in plan.PLAN["states"]:
        t = q["tick"]
        i = np.array(q["amps"])

        def at(s, t=t, i=i):
            return model.state(t + s / plan.STEP, i)

        y = at(0)
        eps = 2e-8
        d = (at(eps)["joule"] - at(-eps)["joule"]) / (2 * eps)
        np.testing.assert_allclose(y["nm"], d, atol=2e-6)
        for k in y:
            np.testing.assert_allclose(y[k], q["prediction"][k], atol=1e-10)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
