"""Joint drive model of all phases (`srmapp.drive.joint`) on analytic flux models, no FE."""
import math

import numpy as np
import pytest
from conftest import make_8_6
from map_fixtures import L0, L1, NR, synthetic_map

from srmapp.drive import coupled as cp
from srmapp.drive import envelope as drive
from srmapp.drive import joint as jt

MACHINE = make_8_6()
Q = MACHINE.n_phases
TAU = 2 * math.pi / MACHINE.n_rotor_poles
VOLTS, R, LIMIT = 100.0, 0.1, 20.0
RESULT = synthetic_map(n_angles=24, psi_sat=0.04)
ANGLES = np.arange(60) * TAU / 60
TABLE = np.arange(drive.N_THETA - 1) * TAU / (drive.N_THETA - 1)


def _stroke(rpm, share):
    capped = drive.capped_map(RESULT, LIMIT)
    env = drive.envelope(RESULT, MACHINE, VOLTS, R, [rpm], current_limit=LIMIT)
    first = drive.min_copper_stroke(capped, MACHINE, VOLTS, R, rpm, share * float(env.torque[0]))
    t = drive._tables(capped, TAU, first.current_limit, drive.N_THETA)
    return first, t


def _rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


@pytest.mark.parametrize("rpm, share, continuous", [(6000.0, 0.5, False), (3000.0, 0.99, False),
                                                    (20000.0, 0.9, True), (30000.0, 0.5, True)])
def test_no_mutual_flux_gives_the_fixed_stroke_of_every_phase(rpm, share, continuous):
    first, t = _stroke(rpm, share)
    assert (first.psi_on > 0) == continuous
    i0 = cp._phase_currents([first.current] * Q, ANGLES, t.theta, TAU, Q)
    psi, _ = cp.map_values(t, ANGLES, i0)
    tr = jt.joint_stroke(ANGLES, psi, i0, cp.map_l_inc(t, ANGLES, i0), period=TAU, rpm=rpm, bus_voltage=VOLTS,
                         resistance=R, current_limit=first.current_limit, theta_on=first.theta_on,
                         theta_off=first.theta_off)
    assert tr.valid and tr.converged and not tr.beyond
    for j in range(Q):
        own = np.interp(TABLE + j * TAU / Q, tr.theta, tr.current[:, j], period=TAU)   # phase j in A's frame
        assert _rms(own - first.current) < 0.005 * _rms(first.current), j


# A linear motor: phase j has L(θ - j·τ/q) of the synthetic map, the neighbours a constant mutual inductance m.
LINEAR = synthetic_map(n_angles=24)


def _matrix(theta, m):
    th = np.asarray(theta)[:, None] - np.arange(Q) * TAU / Q
    eye = np.eye(Q)
    self_l = L0 + L1 * np.cos(NR * th)
    ring = m * (np.roll(eye, 1, 1) + np.roll(eye, -1, 1))
    return np.einsum("tj,jl->tjl", self_l, eye) + ring, -NR * L1 * np.sin(NR * th)


def _phase_a_frame(trace, j):
    return np.interp(TABLE + j * TAU / Q, trace.theta, trace.current[:, j], period=TAU)


def _linear_trace(rpm, volts, limit, on, off, m=0.0):
    mx, _ = _matrix(ANGLES, m)
    zero = np.zeros((ANGLES.size, Q))      # a linear model is its own linearisation at any state
    return jt.joint_stroke(ANGLES, zero, zero, mx, period=TAU, rpm=rpm, bus_voltage=volts, resistance=R,
                           current_limit=limit, theta_on=on * TAU, theta_off=off * TAU)


def test_modes_follow_the_converter():
    # From turn-on the phase is driven at +V, reaches the limit and chops, is driven at -V from turn-off and is
    # held at zero once its current is gone.
    tr = _linear_trace(3000.0, VOLTS, 10.0, 0.5, 0.9)
    assert tr.valid and tr.converged and not tr.beyond
    n = drive.N_THETA - 1
    on, off = round(0.5 * n), round(0.9 * n)
    for j in range(Q):
        shift = j * n // Q
        mode = np.roll(tr.mode[:, j], -(on + shift))
        cur = np.roll(tr.current[:, j], -(on + shift))
        runs = [int(mode[0])] + [int(b) for a, b in zip(mode[:-1], mode[1:]) if a != b]
        assert runs == [jt.VOLTAGE, jt.LIMIT, jt.VOLTAGE, jt.ZERO], j
        assert np.all(cur[mode == jt.ZERO][1:] == 0.0) and cur[0] == 0.0
        held = np.flatnonzero(mode == jt.LIMIT)
        np.testing.assert_allclose(cur[held[1:]], 10.0, rtol=1e-12)
        assert np.flatnonzero(mode == jt.LIMIT)[-1] == off - on - 1     # chops up to turn-off
        assert cur.max() <= 10.0 * (1 + 1e-9)


@pytest.mark.parametrize("volts, valid", [(15.0, False), (20.0, True)])
def test_beyond_when_the_bus_cannot_hold_the_limit_past_alignment(volts, valid):
    # The pulse runs past alignment at the limit: holding it needs ω·dL/dθ·i below -V on the low bus. The envelope's
    # own stroke of one phase gives the same verdict.
    tr = _linear_trace(3000.0, volts, 10.0, 0.5, 1.2)
    assert tr.valid is valid and tr.beyond is not valid and tr.converged
    one = drive.fixed_stroke(drive.capped_map(LINEAR, 10.0), MACHINE, volts, R, 3000.0, 0.5 * TAU, 1.2 * TAU, 10.0)
    assert one.valid is valid
    if valid:
        assert one.psi_on > 0                 # continuous conduction
        assert _rms(_phase_a_frame(tr, 0) - one.current) < 0.005 * _rms(one.current)


def test_shapes_and_pulse_checked():
    zero = np.zeros((ANGLES.size, Q))
    mx, _ = _matrix(ANGLES, 0.0)
    kw = dict(period=TAU, rpm=3000.0, bus_voltage=VOLTS, resistance=R, current_limit=10.0)
    with pytest.raises(ValueError, match="l_inc"):
        jt.joint_stroke(ANGLES, zero, zero, mx[:, :3], theta_on=0.5, theta_off=0.9, **kw)
    with pytest.raises(ValueError, match="theta_on"):
        jt.joint_stroke(ANGLES, zero, zero, mx, theta_on=0.9, theta_off=0.5, **kw)
