"""Small prescribed-current checks. No FE and no new trajectories."""

import shutil

import numpy as np
import pytest

from examples.converter.r53.analyze import START, integral, span
from examples.converter.r53.control import Case, cases, compile_bridge, gates


def test_registered_clocks_are_distinct():
    c = dict(cases())
    assert c["frozen"] == Case()
    for key in ("pwm", "adc", "ctrl"):
        for f in (40000, 80000, 100000):
            q = c[f"{key}_{f}"]
            assert getattr(q, key) == f
            assert all(getattr(q, k) == 20000 for k in {"pwm", "adc", "ctrl"} - {key})
    for q in c.values():
        assert q.vector(50).shape == (21,)
    with pytest.raises(ValueError):
        Case(delay=103).vector(50)


def test_exact_fractional_voltage_integral():
    a = START + np.arange(4) * 10
    b = a + 45
    y = integral(np.array([[10] * 4, [30] * 4], float), 50)
    np.testing.assert_allclose(span(y, a, b, 50), [0.00045, 0.00055, 0.00075, 0.00095])


@pytest.mark.skipif(shutil.which("gcc") is None, reason="diagnostic bridge")
def test_stale_command_and_gate_delays(tmp_path):
    f = compile_bridge(tmp_path)
    amps = np.full((1020, 4), 40.0)
    g, u = gates(f, Case(), amps, 50)
    assert np.all(g[:1004] == [3, 0, 0, 3])
    assert np.all(g[1004:1012] == [3, 0, 0, 0])
    assert np.all(g[1012:] == [3, 3, 0, 0])
    assert np.isfinite(u[0]).all() and np.isnan(u[1:1000]).all()
    assert np.array_equal(amps, np.full_like(amps, 40.0))


def test_wrap_preserves_positive_resistance_on_all_four_phases():
    from examples.converter.r53.analyze import OFF, ON, PITCH, R, ideal_path

    n = 360
    i = np.broadcast_to(np.arange(1, 5), (n, 4))
    psi = np.zeros((n, 4))
    d = {"amps_360": i, "psi_360": psi, "end_psi_360": psi[0], "applied_v_360": R * i}
    v = ideal_path(d, n)
    np.testing.assert_allclose(v["on_r_mwb"], R * i[0] * (OFF - ON) * PITCH * 1e-6)
