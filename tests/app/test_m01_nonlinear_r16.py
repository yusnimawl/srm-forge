"""Cross-check all derived quantities from the same scalar potential."""

import numpy as np
import pytest

from examples.converter.r15.patch import STEP, restore
from examples.converter.r16.model import Table, state


@pytest.mark.parametrize("method", ["flux", "current"])
def test_energy(method):
    grid = np.linspace(0, 2 * np.pi, 52, endpoint=False)
    a = 5 * np.arange(121)
    table = Table((0.002 + 0.001 * np.cos(grid[:, None])) * 100 * np.tanh(a / 100), 5)
    m = restore()
    i = np.array([1.2, 12.1, 63.2, 75.7])
    t = 63.48

    def evaluate(d, x):
        return state(m, d, x, table.coefficients(d, x), method)

    p = evaluate(t, i)
    h = 1e-5
    for j, v in enumerate(np.eye(4)):
        b, c = evaluate(t, i + h * v), evaluate(t, i - h * v)
        assert (b["joule"] - c["joule"]) / (2 * h) == pytest.approx(
            p["psi"][j], abs=1e-7
        )
        np.testing.assert_allclose(
            (b["psi"] - c["psi"]) / (2 * h), p["h"][j], atol=1e-7
        )
    assert (evaluate(t + h, i)["joule"] - evaluate(t - h, i)["joule"]) / (
        2 * h * STEP
    ) == pytest.approx(p["nm"], abs=1e-5)
    zero = evaluate(t, np.zeros(4))
    assert zero["joule"] == zero["nm"] == 0 and not zero["psi"].any()
    with pytest.raises(ValueError):
        evaluate(t, -i)
