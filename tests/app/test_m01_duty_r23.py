"""Check magnetic inversion and event localization without an energized runner."""

import numpy as np

from examples.converter.r18.run import RATE
from examples.converter.r22.plan import probes
from examples.converter.r23.run import (
    HERE,
    Startup,
    coeff,
    currents,
    guards,
    read,
    root,
)


def test_joint_inverse():
    m = Startup()
    for _, t, i in probes(m):
        time = t / RATE * 1e9
        _, H, b, _ = coeff(m, time)
        s = m.state(t, i)
        x, _, _ = currents(H, s["psi"] - b - 1e-5 * (i == 0))
        np.testing.assert_allclose(x, i, atol=1e-10)
    assert np.isfinite(coeff(m, 225000)[1]).all()
    assert guards() == read(HERE / "plan.json")


def test_event_on_synthetic_linear_model():
    class Fixed:
        x = np.array([1])
        zero = type(
            "Constant", (), {"curve": staticmethod(lambda t: np.eye(4) * 0.001)}
        )

    model = Fixed()
    i = np.array([0, 0.01, 2, 4])
    ns = root(model, 170000, 50, i, i * 0.001, np.array([-297, -297, 293, 293]))
    assert 170033 < ns < 170034
