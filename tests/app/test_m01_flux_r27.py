import numpy as np
import pytest

from examples.converter.r27 import plan
from examples.converter.r27.flux import eliminate, step
from examples.converter.static_batch import authorize


def test_complementarity():
    target = np.array([0.0, 0.002, -0.002, -0.004])
    core = np.array([0.001, 0.002, -0.004, 0.001])
    i, active = eliminate(target, core, 4e-5)
    np.testing.assert_allclose(i, [0, 0, 50, 0])
    np.testing.assert_array_equal(active, i > 0)
    gap = core + 4e-5 * i - target
    assert np.all(gap >= -1e-16) and abs(i @ gap) < 1e-15
    with pytest.raises(ValueError, match="linkage"):
        eliminate(target, core, 0)


@pytest.mark.parametrize("k", range(5))
def test_eliminated_tangent(k):
    g = np.random.default_rng(73)
    A = g.normal(size=(12, 12))
    K = A.T @ A + np.eye(12)
    F = g.normal(size=(12, k)) / 10
    rhs = g.normal(size=12)
    response = np.linalg.solve(K, np.column_stack((rhs, F)))
    np.testing.assert_allclose(
        step(response, F, 0.06, 4e-5),
        np.linalg.solve(K + 0.06 * (F @ F.T) / 4e-5, rhs),
        atol=1e-12,
    )


def test_r27_frozen():
    assert plan.digest(plan.generate()) == plan.digest(plan.PLAN)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
