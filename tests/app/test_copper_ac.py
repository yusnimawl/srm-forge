import json
import math

import numpy as np
import pytest
from conftest import make_8_6

from srmapp.copper import MU0, ac_copper_loss, ac_copper_parts, proximity_factor
from srmapp.requirements import Requirements
from srmapp.sizing import estimates as est
from srmapp.sizing.winding import wire_windings
from srmapp.wire import LitzWire, RoundWire, RectangularWire
from srmcore.materials.library import load_material

P = make_8_6()
ALPHA = load_material("copper").temperature_coefficient


def _req(**kw):
    values = dict(peak_power_w=1000.0, peak_torque_nm=3.2, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    values.update(kw)
    return Requirements(**values)


def _setup(d=1.0e-3, **kw):
    wire = RoundWire(diameter=d, outer_diameter=d * 1.08)
    req = _req(wires=[wire], phase_current_a=50.0, **kw)
    return wire, wire_windings(P, req, 0, 40e6)[0]


def _loss(wire, w, f, b_amp, d_scale=1.0, temperature=120.0):
    n = 64
    t = np.arange(n) / n
    current = 30.0 * np.sin(2 * np.pi * t)
    b = np.zeros((n, 4, 2))
    b[:, :, 0] = b_amp * np.sin(2 * np.pi * t)[:, None]
    return ac_copper_loss(w, wire, current, 1 / f, b, np.array(["a", "a", "b", "b"]), np.ones(4) * 1e-5, P,
                          temperature)


def test_resistance_follows_temperature():
    _, w20 = _setup()
    r = lambda t: est.series_resistance(P, w20.turns, w20.copper_area, t)
    assert r(120.0) / r(20.0) == pytest.approx(1 + ALPHA * 100)
    assert w20.resistance == pytest.approx(r(120.0) / w20.paths**2)
    hot = wire_windings(P, _req(wires=[RoundWire(diameter=1e-3, outer_diameter=1.08e-3)], phase_current_a=50.0,
                                winding_temperature_c=20.0), 0, 40e6)[0]
    assert hot.resistance == pytest.approx(r(20.0) / hot.paths**2)


def test_ac_tends_to_zero_at_low_frequency():
    wire, w = _setup()
    dc = 0.5 * 30.0**2 * w.resistance * P.n_phases
    assert _loss(wire, w, 1.0, 0.5) < 0.05 * dc
    assert _loss(wire, w, 1.0, 0.5) == pytest.approx(_loss(wire, w, 10.0, 0.5) / 100, rel=0.01)


def test_proximity_scales_d4_f2():
    w1, win = _setup(1.0e-4)
    w2 = RoundWire(diameter=2.0e-4, outer_diameter=2.16e-4)
    # tiny strands at low f: skin negligible, proximity dominates and follows d^4 f^2
    base = _loss(w1, win, 50.0, 0.5)
    assert _loss(w2, win, 50.0, 0.5) == pytest.approx(16 * base, rel=0.02)
    assert _loss(w1, win, 100.0, 0.5) == pytest.approx(4 * base, rel=0.02)


def test_density_mode_skips_ac():
    _, w = _setup()
    assert ac_copper_loss(w, None, np.ones(8), 0.01, np.zeros((8, 2, 2)), np.array(["a", "b"]), np.ones(2), P,
                          120.0) is None


def test_other_wires_use_equivalent_diameter():
    _, w = _setup()
    litz = LitzWire(strand_diameter=1e-4, strands=10, outer_diameter=1e-3)
    rect = RectangularWire(width=2e-3, height=1e-3, insulation=1e-4)
    assert _loss(litz, w, 400.0, 0.5) > 0 and _loss(rect, w, 400.0, 0.5) > _loss(litz, w, 400.0, 0.5)


def test_default_temperature_and_old_setup():
    assert _req().winding_temperature_c == 120.0
    data = json.loads(_req().model_dump_json())
    data.pop("winding_temperature_c")
    assert Requirements.model_validate(data).winding_temperature_c == 120.0


def test_reversing_field_gives_proximity_at_the_fundamental():
    wire, w = _setup(1.0e-4)
    f, b_amp, n = 50.0, 0.5, 64
    t = np.arange(n) / n
    b = np.zeros((n, 3, 2))
    b[:, :, 0] = b_amp * np.sin(2 * np.pi * t)[:, None]
    got = ac_copper_loss(w, wire, np.zeros(n), 1 / f, b, np.array(["a", "a", "b"]), np.array([1.0, 2.0, 3.0]), P,
                         120.0)
    rho = load_material("copper").resistivity_at(120.0)
    n_strands = w.turns * w.strands * P.n_stator_poles
    want = n_strands * np.pi * 2 * P.stack_length * (1.0e-4) ** 4 * (2 * np.pi * f) ** 2 * b_amp**2 / (128 * rho)
    assert got == pytest.approx(want, rel=1e-6)


def test_cut_process_default_and_validation():
    from pydantic import ValidationError
    assert _req().cut_process == "unspecified"
    data = json.loads(_req().model_dump_json())
    data.pop("cut_process", None)
    assert Requirements.model_validate(data).cut_process == "unspecified"
    with pytest.raises(ValidationError):
        Requirements.model_validate({**data, "cut_process": "saw"})


def test_ac_parts_sum_unchanged():
    from srmapp.copper import ac_copper_parts
    wire, w = _setup()
    n = 64
    t = np.arange(n) / n
    b = np.zeros((n, 4, 2))
    b[:, :, 0] = 0.4 * np.sin(2 * np.pi * t)[:, None]
    args = (w, wire, 30.0 * np.sin(2 * np.pi * t), 1 / 400.0, b, np.array(["a", "a", "b", "b"]),
            np.ones(4) * 1e-5, P, 120.0)
    skin, prox = ac_copper_parts(*args)
    assert skin > 0 and prox > 0
    assert skin + prox == ac_copper_loss(*args)
    assert ac_copper_parts(w, None, *args[2:]) is None


RHO = 2.1e-8


def _delta(omega):
    return math.sqrt(2 * RHO / (omega * MU0))


def test_proximity_factor_low_frequency_limit():
    omega = 2 * math.pi * 50
    assert proximity_factor(0.05 * _delta(omega), omega, RHO) == pytest.approx(1.0, rel=1e-3)


def test_proximity_factor_at_most_one_and_falling():
    omega = 2 * math.pi * 1000
    x = np.linspace(0.1, 10, 60)
    k = [proximity_factor(xi * _delta(omega), omega, RHO) for xi in x]
    assert all(0 < v <= 1 + 1e-12 for v in k)
    assert all(b <= a + 1e-12 for a, b in zip(k, k[1:]))


def test_proximity_exact_grows_as_sqrt_omega_when_thick():
    d, omega = 20e-3, 2 * math.pi * 5000            # d/delta about 20
    low = lambda w: w**2                              # low-frequency loss up to a constant
    exact = lambda w: proximity_factor(d, w, RHO) * low(w)
    assert exact(4 * omega) / exact(omega) == pytest.approx(2.0, rel=0.1)


def test_exact_proximity_not_above_default():
    wire, w = _setup(d=1.0e-3)
    args = (w, wire, 30.0 * np.sin(2 * np.pi * np.arange(64) / 64), 1 / 3000.0,
            np.stack([0.3 * np.sin(2 * np.pi * np.arange(64) / 64)[:, None].repeat(4, 1), np.zeros((64, 4))], axis=2),
            np.array(["a", "a", "b", "b"]), np.ones(4) * 1e-5, P, 120.0)
    skin, prox = ac_copper_parts(*args)
    skin_x, prox_x = ac_copper_parts(*args, exact_proximity=True)
    assert skin_x == skin and 0 < prox_x <= prox
