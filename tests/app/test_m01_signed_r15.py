"""Verify signed zero-state transport without launching a worker."""

import numpy as np
import pytest

from examples.converter.r12.rebuild import bounds
from examples.converter.r15.patch import REFLECT, SHIFT, STEP, restore, sector
from examples.converter.r15.run import PLAN, authorize, generate


def test_signed_coverage():
    a, b = sector(), restore()
    np.testing.assert_array_equal(np.linalg.matrix_power(SHIFT, 4), -np.eye(4))
    for n in (0, 1):
        h = a.curve(50 * STEP, n)
        np.testing.assert_allclose(
            (-1) ** n * REFLECT @ h @ REFLECT.T, a.curve(54 * STEP, n), atol=2e-6
        )
        x = np.linspace(0, 208, 211) * STEP
        np.testing.assert_allclose(
            SHIFT @ b.curve(x, n) @ SHIFT.T, b.curve(x + 52 * STEP, n), atol=1e-12
        )
    assert min(u["min_uh"] for u in bounds(b)) > 538
    assert not b.state(208, np.zeros(4))["psi"].any()


def test_separation():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize({}, None)
    for p, q in zip(PLAN["states"], generate()["states"], strict=True):
        assert p["label"] == q["label"]
        for k in ("amps", "psi", "nm", "joule", "h"):
            np.testing.assert_allclose(
                p["prediction"][k], q["prediction"][k], atol=1e-12
            )
