"""No FE, archive or controller trajectory."""

import numpy as np
import pytest

from examples.converter.r25 import plan
from examples.converter.static_batch import authorize


def test_offsets():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    m = plan.Startup()
    for _, t, i, c in plan.probes(m):
        y = plan.predict(m, t, i)
        np.testing.assert_allclose((y["psi"] - m.p(t * plan.STEP))[2:], c, atol=1e-13)
        with pytest.raises(ValueError, match="outside local"):
            m.state(t, i)


def test_energy_derivatives():
    m = plan.Startup()
    x = np.linspace(0, 2 * np.pi, 104, endpoint=False)
    a = np.arange(121) * 4.0
    tab = plan.Table((0.001 + 0.00072 * np.cos(x[:, None])) * 60 * np.tanh(a / 60), 4.0)

    def evaluate(t, i):
        return plan.predict(m, t, i, plan.coefficients(tab, m, t, i))

    _, t, i, _ = next(plan.probes(m))
    p = evaluate(t, i)
    h = 1e-5
    derivative = (evaluate(t + h, i)["joule"] - evaluate(t - h, i)["joule"]) / (
        2 * h * plan.STEP
    )
    assert derivative == pytest.approx(p["nm"], abs=1e-5)
    for j in (2, 3):
        d = np.eye(4)[j] * h
        b, c = evaluate(t, i + d), evaluate(t, i - d)
        assert (b["joule"] - c["joule"]) / (2 * h) == pytest.approx(
            p["psi"][j], abs=1e-7
        )
        np.testing.assert_allclose(
            (b["psi"] - c["psi"]) / (2 * h), p["h"][j], atol=1e-7
        )
