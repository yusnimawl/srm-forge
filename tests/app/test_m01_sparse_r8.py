"""Coverage and periodic energy diagnostics require no FE software."""

import numpy as np
import pytest

from examples.converter.r8.audit import STEP, check, closure, curve, evaluate


def test_derivatives_and_periodic_integral():
    rows = []
    for k in range(0, 208, 8):
        i = np.sin(k * STEP * 6) * np.arange(1, 5)
        rows.append(
            {"tick": k, "amps": i, "psi": 0.001 * i, "nm": 2.0, "h": 0.001 * np.eye(4)}
        )
    fit = curve(rows, 3)
    assert closure(rows, fit) == pytest.approx(2 * 208 * STEP * 1896.18)
    for theta in [0.12, 0.93, 0, 208 * STEP]:
        i = np.array([1.0, 2.0, 3.0, 4.0])
        p, h, t, _ = evaluate(fit, theta, i)
        np.testing.assert_allclose(p, 0.001 * i)
        np.testing.assert_allclose(h, 0.001 * np.eye(4))
        assert t == pytest.approx(2)


def test_sparse_cannot_enable_replay():
    rows, power = check()
    for d in [3, 5]:
        group = [r for r in rows if r["degree"] == d]
        assert len({r["tick"] for r in group if r["source"] == "omitted"}) == 52
        assert all(r["verdict"] == "miss" for r in group if r["source"] == "probe")
        assert abs(power[str(d)]) > 5
