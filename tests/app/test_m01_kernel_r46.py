import numpy as np

from examples.converter.r46.kernel import SECOND, N, kernel


def test_periodic_even_reciprocal_kernel():
    x = np.array([[0.2, -0.7, 0.3, -0.6, 0.13]])
    y = np.array([[0.5, 0.8, -1.1, 0.0, -0.42]])
    a = kernel(x, y, 0.07)
    np.testing.assert_allclose(kernel(y, x, 0.07), a.T, atol=1e-12)
    np.testing.assert_allclose(
        kernel(x + [0, 0, 0, 0, np.pi / 3], y, 0.07), a, atol=1e-12
    )
    np.testing.assert_allclose(
        kernel(x * [-1, -1, -1, -1, 1], y, 0.07)[0], a[0], atol=1e-12
    )
    np.testing.assert_allclose(kernel(x * 0, y, 0.07)[:5], 0, atol=1e-14)


def test_kernel_derivatives():
    x = np.array([[0.2, -0.7, 0.3, -0.6, 0.13]])
    y = np.array([[0.5, 0.8, -1.1, 0.0, 0.12]])
    width = 0.14
    a = kernel(x, y, width)
    for j in range(5):
        d = np.eye(5)[j] * 1e-6
        deriv = (kernel(x + d, y, width) - kernel(x - d, y, width)) / 2e-6
        if j == 4:
            np.testing.assert_allclose(deriv[:5] * width, a[N:], atol=1e-9)
        else:
            np.testing.assert_allclose(deriv[0], a[1 + j], atol=1e-9)
            for k in range(4):
                index = SECOND.index(tuple(sorted([k, j])))
                np.testing.assert_allclose(deriv[1 + k], a[5 + index], atol=1e-9)


def test_dual_uses_fixed_flux_derivative_and_reciprocal_matrix():
    from examples.converter.r46.kernel import target

    a = np.diag([2, 3, 5, 7])
    i = np.arange(1, 5)
    r = {
        "amps": i,
        "mixed": i,
        "physical": {"psi": a @ i, "h": a, "coenergy": i @ a @ i / 2, "vw": 1.5},
        "theta": 0.1,
    }
    x, y = target(r, True, 1, 1)
    np.testing.assert_allclose(x[:4], a @ i)
    np.testing.assert_allclose(y[1:5], i)
    assert y[N] == -1.5
    np.testing.assert_allclose(y[N + 1 :], -np.linalg.solve(a, i))
    np.testing.assert_allclose(y[5:N], [np.linalg.inv(a)[j, k] for j, k in SECOND])


def test_budget_counts_only_one_allowance():
    from examples.converter.r46.cost import estimate

    data = {r["scenario"]: r for r in estimate()}
    assert 3 < data["placement_only_r44"]["affordable_pairs_per_pitch"] < 3.1
    assert data["group_0_us"]["ratio"] > 23
