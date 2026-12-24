"""Synthetic coupled variational system. No field dispatch."""

import numpy as np
import pytest

from examples.converter.r9.reduced import solve
from examples.converter.r9.run import PLAN, authorize, digest, generate


def test_symmetric_tangent_and_energy():
    K = np.array([[3.0, -1.0], [-1.0, 2.0]])
    F = np.array([[1.0, -0.1], [0.0, 2.0]])
    H = F.T @ np.linalg.solve(K, F)
    for i in (np.zeros(2), np.array([3.0, -2.0])):
        _, w, p, h, r, _ = solve([], K, F, i, np.zeros(2))
        np.testing.assert_allclose(H, h)
        np.testing.assert_allclose(p, h @ i)
        assert w == pytest.approx(i @ p / 2) and r < 1e-12


def test_quartic():
    class Law:
        def nu_dnu(self, b2):
            return 1 + b2, np.ones_like(b2)

        def energy_density(self, b):
            return 0.5 * b**2 + 0.25 * b**4

    _, w, p, h, _r, _ = solve(
        [(Law(), np.ones(1), np.array([[[1.0], [0.0]]]))],
        np.zeros((1, 1)),
        np.eye(1),
        np.array([10.0]),
        np.zeros(1),
    )
    assert (
        w == pytest.approx(14)
        and p[0] == pytest.approx(2)
        and h[0, 0] == pytest.approx(1 / 13)
    )


def test_registered_captures():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize({}, None)
    assert digest(generate()) == digest(PLAN) and len(PLAN["states"]) == 6
