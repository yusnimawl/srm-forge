"""Joint drive model of all phases (`srmapp.drive.joint`) on analytic flux models, no FE."""
import dataclasses
import math
from pathlib import Path

import numpy as np
import pytest
from conftest import make_8_6
from map_fixtures import L0, L1, NR, synthetic_map

from srmapp.drive import coupled as cp
from srmapp.drive import envelope as drive
from srmapp.drive import joint as jt
from srmapp.stack import RATED_ALLOWANCE
from srmcore.maps.stroke import StrokeValues

MACHINE = make_8_6()
Q = MACHINE.n_phases
TAU = 2 * math.pi / MACHINE.n_rotor_poles
VOLTS, R, LIMIT = 100.0, 0.1, 20.0
RESULT = synthetic_map(n_angles=24, psi_sat=0.04)
ANGLES = np.arange(60) * TAU / 60
TABLE = np.arange(drive.N_THETA - 1) * TAU / (drive.N_THETA - 1)


def _stroke(rpm, share, result=RESULT):
    capped = drive.capped_map(result, LIMIT)
    env = drive.envelope(result, MACHINE, VOLTS, R, [rpm], current_limit=LIMIT)
    first = drive.min_copper_stroke(capped, MACHINE, VOLTS, R, rpm, share * float(env.torque[0]))
    t = drive._tables(capped, TAU, first.current_limit, drive.N_THETA)
    return first, t


def _rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def _no_coupling(t, first, rpm, volts=VOLTS):
    """The joint stroke whose all-phase state is the map's own: flux and incremental inductance of every phase from
    the table at the drive model's currents."""
    i0 = cp._phase_currents([first.current] * Q, ANGLES, t.theta, TAU, Q)
    psi, _ = cp.map_values(t, ANGLES, i0)
    return jt.joint_stroke(t, ANGLES, psi, i0, cp.map_l_inc(t, ANGLES, i0), rpm=rpm, bus_voltage=volts, resistance=R,
                           theta_on=first.theta_on, theta_off=first.theta_off)


SAT02 = synthetic_map(n_angles=24, psi_sat=0.02)
SAT015 = synthetic_map(n_angles=48, psi_sat=0.015, currents=np.linspace(0, 20, 41))


@pytest.mark.parametrize("rpm, share, continuous", [(6000.0, 0.5, False), (3000.0, 0.99, False),
                                                    (20000.0, 0.9, True), (30000.0, 0.5, True)])
def test_no_mutual_flux_gives_the_fixed_stroke_of_every_phase(rpm, share, continuous):
    first, t = _stroke(rpm, share)
    assert (first.psi_on > 0) == continuous
    tr = _no_coupling(t, first, rpm)
    assert tr.valid and tr.converged and not tr.beyond
    for j in range(Q):
        own = np.interp(TABLE + j * TAU / Q, tr.theta, tr.current[:, j], period=TAU)   # phase j in A's frame
        assert _rms(own - first.current) < 1e-6 * _rms(first.current), j


@pytest.mark.parametrize("result", [SAT02, SAT015], ids=["sat02", "sat015"])
@pytest.mark.parametrize("rpm", [3000.0, 6000.0, 12000.0, 20000.0])
@pytest.mark.parametrize("share", [0.5, 0.9])
def test_no_mutual_flux_on_a_strongly_saturated_map_gives_the_fixed_stroke(result, rpm, share):
    # The phase's own flux is read on the table rows, so a map whose flux bends sharply between the stroke angles
    # still gives the drive model's stroke exactly.
    first, t = _stroke(rpm, share, result)
    tr = _no_coupling(t, first, rpm)
    assert tr.valid and tr.converged
    for j in range(Q):
        own = np.interp(TABLE + j * TAU / Q, tr.theta, tr.current[:, j], period=TAU)
        assert _rms(own - first.current) < 1e-6 * _rms(first.current), j


HIGH_L = synthetic_map(n_angles=24, l0=1.1e-3, l1=0.9e-3)


def _beyond_case(on, off, volts=60.0, limit=12.0, rpm=12000.0):
    n = drive.N_THETA - 1
    capped = drive.capped_map(HIGH_L, limit)
    t = drive._tables(capped, TAU, limit, drive.N_THETA)
    run = drive._run(t, rpm * 2 * math.pi / 60, volts, R, np.array([on]), np.array([off]), np.zeros(1))
    one = drive.fixed_stroke(capped, MACHINE, volts, R, rpm, on / n * TAU, off / n * TAU, limit)
    return t, run, one, _no_coupling(t, one, rpm, volts)


def test_single_pulse_beyond_the_limit_is_valid_as_in_the_envelope():
    # The tail after turn-off would need more than -V to stay under the limit, and the current is back to zero
    # before the next turn-on: the envelope keeps the stroke, and so does the joint model, which reports `beyond`.
    t, run, one, tr = _beyond_case(93, 224)
    assert run[5][0] and run[3][0] == 0.0               # beyond, and the flux is gone at the end of the period
    assert one.valid and one.psi_on == 0.0
    assert tr.valid and tr.beyond and tr.converged
    for j in range(Q):
        own = np.interp(TABLE + j * TAU / Q, tr.theta, tr.current[:, j], period=TAU)
        assert _rms(own - one.current) < 1e-6 * _rms(one.current), j


def test_single_pulse_beyond_with_a_tail_under_one_percent_is_valid():
    # The envelope's single-pulse rule lets the flux end the period at up to 1 % of its peak; its trace starts from
    # zero. The joint model keeps the stroke too, at its periodic state: the envelope's stroke started from the flux
    # it ends with.
    t, run, one, tr = _beyond_case(88, 184)
    end, peak = run[3][0], run[4][0]
    assert run[5][0] and 0 < end <= 0.01 * peak
    assert one.valid and one.psi_on == 0.0
    assert tr.valid and tr.beyond and tr.converged
    *_, i_r = drive._run(t, 12000.0 * 2 * math.pi / 60, 60.0, R, np.array([88]), np.array([184]), np.array([end]),
                         trace=True)
    periodic = np.roll(i_r[:-1, 0], 88)
    for j in range(Q):
        own = np.interp(TABLE + j * TAU / Q, tr.theta, tr.current[:, j], period=TAU)
        assert _rms(own - periodic) < 1e-6 * _rms(periodic), j
        assert _rms(own - one.current) < 0.02 * _rms(one.current), j


# A linear motor with constant mutual inductance: phase j has L(θ - j·τ/q) of the synthetic map, the neighbours m.
LINEAR = synthetic_map(n_angles=24)


def _matrix(theta, m):
    th = np.asarray(theta)[:, None] - np.arange(Q) * TAU / Q
    eye = np.eye(Q)
    self_l = L0 + L1 * np.cos(NR * th)
    ring = m * (np.roll(eye, 1, 1) + np.roll(eye, -1, 1))
    return np.einsum("tj,jl->tjl", self_l, eye) + ring, -NR * L1 * np.sin(NR * th)


def _linear_solve(m):
    def solve(angles, currents, start):
        mx, dl = _matrix(angles, m)
        return StrokeValues(angles, np.einsum("tjl,tl->tj", mx, currents), np.sum(0.5 * dl * currents**2, axis=1),
                            None, mx)
    return solve


def _direct(m, rpm, volts, limit, on, off, refine=4, n=drive.N_THETA - 1, max_periods=3000):
    """Direct joint integration of the exact linear model on a grid `refine` times finer, by active sets: each step
    takes every phase's voltage, then holds at 0 the phases whose current would fall below it and at the limit
    those above it in the pulse, until none is left. Returns (angles, currents) of the periodic state."""
    nf = n * refine
    dth, omega = TAU / nf, rpm * 2 * math.pi / 60
    mx, _ = _matrix(np.arange(nf + 1) * dth, m)
    shift = np.arange(Q) * n // Q * refine
    pulse = ((np.arange(nf)[:, None] - shift - on * refine) % nf) < (off - on) * refine
    psi, i = np.zeros(Q), np.zeros(Q)
    for _ in range(max_periods):
        psi_start, rec = psi.copy(), np.empty((nf, Q))
        for b in range(nf):
            rec[b] = i
            trial = psi + (np.where(pulse[b], volts, -volts) - R * i) / omega * dth
            mb, fixed, val = mx[b + 1], np.zeros(Q, bool), np.zeros(Q)
            while True:
                free, i = ~fixed, val.copy()
                if free.any():
                    rhs = trial[free] - mb[np.ix_(free, fixed)] @ val[fixed]
                    i[free] = np.linalg.solve(mb[np.ix_(free, free)], rhs)
                low, high = free & (i < 0), free & pulse[b] & (i > limit)
                if not (low.any() or high.any()):
                    break
                fixed |= low | high
                val[high] = limit
            psi = np.where(fixed, mb @ i, trial)
        if np.abs(psi - psi_start).max() < 1e-12:
            return np.arange(nf) * dth, rec
    raise AssertionError("the direct integration found no periodic state")


@pytest.mark.parametrize("rpm, share, m", [(6000.0, 0.5, 2e-4), (3000.0, 0.9, 4e-4), (9000.0, 0.9, -3e-4)])
def test_linear_coupled_motor_settles_in_two_passes_on_the_direct_solution(rpm, share, m):
    # Where the current limit holds the phases (3000 r/min at 90 %) the first pass already moves the currents by less
    # than the tolerance and settles; elsewhere the second pass settles on the exact model's flux.
    env = drive.envelope(LINEAR, MACHINE, VOLTS, R, [rpm], current_limit=LIMIT)
    required = share * float(env.torque[0]) / (1 + RATED_ALLOWANCE)
    c = cp.coupled_on_map(LINEAR, MACHINE, VOLTS, R, LIMIT, rpm, required, _linear_solve(m), ANGLES)
    assert c.passes == (1 if rpm == 3000.0 else 2) and not c.unsettled
    assert c.last_change < cp.COUPLING_TOL
    if c.passes == 2:
        assert c.flux_residual < 1e-9
    n = drive.N_THETA - 1
    theta, rec = _direct(m, rpm, VOLTS, c.current_limit, round(c.theta_on / TAU * n), round(c.theta_off / TAU * n))
    for j in range(Q):
        ref = np.interp(ANGLES, theta, rec[:, j], period=TAU)
        assert _rms(c.currents[:, j] - ref) < 0.005 * _rms(ref), j


def _phase_a_frame(trace, j):
    return np.interp(TABLE + j * TAU / Q, trace.theta, trace.current[:, j], period=TAU)


def _linear_tables(limit):
    return drive._tables(drive.capped_map(LINEAR, limit), TAU, limit, drive.N_THETA)


def _linear_trace(rpm, volts, limit, on, off, m=0.0):
    mx, _ = _matrix(ANGLES, m)
    zero = np.zeros((ANGLES.size, Q))      # a linear model is its own linearisation at any state
    return jt.joint_stroke(_linear_tables(limit), ANGLES, zero, zero, mx, rpm=rpm, bus_voltage=volts, resistance=R,
                           theta_on=on * TAU, theta_off=off * TAU)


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
        np.testing.assert_allclose(cur[held[1:]], 10.0, rtol=1e-9)      # the period's start: its periodic tolerance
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


class _CrossSaturating:
    """W' = Σ_j ½ l_j i_j² + A·B·log cosh(u/B), u = Σ_j k_j i_j, with l_j and k_j of phase j at θ - j·τ/q: every phase
    links a shared saturable path, so ψ_j = l_j i_j + k_j·A·tanh(u/B) and the torque ∂W'/∂θ are energy-consistent."""

    def __init__(self, l0=0.5e-3, l1=0.3e-3, k0=1.0, k1=0.5, a=0.03, b=8.0):
        self.l0, self.l1, self.k0, self.k1, self.a, self.b = l0, l1, k0, k1, a, b

    def _lk(self, th):
        c, s = np.cos(NR * th), np.sin(NR * th)
        return self.l0 + self.l1 * c, -NR * self.l1 * s, self.k0 + self.k1 * c, -NR * self.k1 * s

    def solve(self, angles, currents, start=None):
        l, dl, k, dk = self._lk(np.asarray(angles)[:, None] - np.arange(Q) * TAU / Q)
        u = np.sum(k * currents, axis=1)
        f1, f2 = self.a * np.tanh(u / self.b), self.a / self.b / np.cosh(u / self.b) ** 2
        psi = l * currents + k * f1[:, None]
        torque = np.sum(0.5 * dl * currents**2, axis=1) + f1 * np.sum(dk * currents, axis=1)
        l_inc = np.einsum("tj,jl->tjl", l, np.eye(Q)) + f2[:, None, None] * k[:, :, None] * k[:, None, :]
        return StrokeValues(angles, psi, torque, None, l_inc)

    def own_map(self):
        """The map of phase A alone (the other phases open)."""
        r = synthetic_map(n_angles=48, currents=np.linspace(0, 20, 41), la_node=False)
        l, dl, k, dk = self._lk(r.angles[:, None])
        i = r.currents[None, :]
        psi = np.zeros(r.psi.shape)
        psi[..., 0] = l * i + k * self.a * np.tanh(k * i / self.b)
        torque = 0.5 * dl * i**2 + self.a * np.tanh(k * i / self.b) * dk * i
        return dataclasses.replace(r, psi=psi, torque_arkkio=torque, torque_virtual_work=torque)


def _frozen_offset(result, solve, rpm, required, passes=cp.MAX_PASSES):
    """The phase-by-phase re-run the joint solve replaces: each phase runs phase A's voltage equation with the mutual
    flux of the last all-phase solve frozen as an offset. Returns (settled, valid)."""
    base = cp.uncoupled_on_map(result, MACHINE, VOLTS, R, LIMIT, rpm, required, ANGLES)
    first, t = base.first, base.tables
    capped = drive.capped_map(result, LIMIT)
    cur = [first.current] * Q
    for _ in range(passes):
        currents = cp._phase_currents(cur, ANGLES, t.theta, TAU, Q)
        own, _ = cp.map_values(t, ANGLES, currents)
        mutual = solve(ANGLES, currents).psi - own
        new, change = [], 0.0
        for j in range(Q):
            offset = np.interp(t.theta + j * TAU / Q, ANGLES, mutual[:, j], period=TAU)
            tr = drive.fixed_stroke(capped, MACHINE, VOLTS, R, rpm, first.theta_on, first.theta_off,
                                    first.current_limit, flux_offset=offset)
            if not tr.valid:
                return False, False
            change = max(change, _rms(tr.current - cur[j]) / _rms(cur[j]))
            new.append(tr.current)
        if change < cp.COUPLING_TOL:
            return True, True
        cur = new
    return False, True


@pytest.mark.parametrize("rpm", [3000.0, 6000.0])
def test_cross_saturation_settles_where_the_frozen_offset_does_not(rpm):
    motor = _CrossSaturating()
    result = motor.own_map()
    env = drive.envelope(result, MACHINE, VOLTS, R, [rpm], current_limit=LIMIT)
    required = 0.7 * float(env.torque[0]) / (1 + RATED_ALLOWANCE)
    assert _frozen_offset(result, motor.solve, rpm, required) == (False, True)
    c = cp.coupled_on_map(result, MACHINE, VOLTS, R, LIMIT, rpm, required, motor.solve, ANGLES)
    assert not c.unsettled and c.passes <= cp.MAX_PASSES
    assert c.last_change < cp.COUPLING_TOL and c.flux_residual < cp.FLUX_TOL
    assert c.coupling_rel > 0.05                       # the shared path aids every phase
    # the energy balance of the settled stroke equals the model's torque at its currents
    v = motor.solve(ANGLES, c.currents)
    t = drive._tables(drive.capped_map(result, LIMIT), TAU, c.current_limit, drive.N_THETA)
    tr = jt.joint_stroke(t, ANGLES, v.psi, c.currents, v.l_inc, rpm=rpm, bus_voltage=VOLTS, resistance=R,
                         theta_on=c.theta_on, theta_off=c.theta_off)
    assert tr.valid
    assert tr.torque_loop == pytest.approx(float(np.mean(v.torque)), rel=0.01)
    assert float(np.mean(v.torque)) - c.loss_torque_nm == pytest.approx(c.torque_coupled_nm, rel=1e-12)


def test_shapes_and_pulse_checked():
    zero = np.zeros((ANGLES.size, Q))
    mx, _ = _matrix(ANGLES, 0.0)
    t = _linear_tables(10.0)
    kw = dict(rpm=3000.0, bus_voltage=VOLTS, resistance=R)
    with pytest.raises(ValueError, match="l_inc"):
        jt.joint_stroke(t, ANGLES, zero, zero, mx[:, :3], theta_on=0.5, theta_off=0.9, **kw)
    with pytest.raises(ValueError, match="theta_on"):
        jt.joint_stroke(t, ANGLES, zero, zero, mx, theta_on=0.9, theta_off=0.5, **kw)


def test_strength_zero_runs_the_map_alone():
    # Strength 0 drops w, G and M: the stroke equals the one whose all-phase state is the map's own, whatever flux
    # and inductance the state carries.
    rpm = 20000.0
    first, t = _stroke(rpm, 0.9)
    i0 = cp._phase_currents([first.current] * Q, ANGLES, t.theta, TAU, Q)
    psi, _ = cp.map_values(t, ANGLES, i0)
    l_inc = cp.map_l_inc(t, ANGLES, i0)
    m = np.roll(np.eye(Q), 1, axis=1) + np.roll(np.eye(Q), -1, axis=1)
    coupled_l = 0.5 * l_inc + 2e-4 * m[None]
    tr = jt.joint_stroke(t, ANGLES, 0.6 * psi + 1e-3, i0, coupled_l, rpm=rpm, bus_voltage=VOLTS, resistance=R,
                         theta_on=first.theta_on, theta_off=first.theta_off, strength=0.0)
    ref = _no_coupling(t, first, rpm)
    assert tr.valid and ref.valid
    np.testing.assert_allclose(tr.current, ref.current, rtol=0, atol=1e-9 * float(np.abs(ref.current).max()))


@pytest.mark.parametrize("strength", [-0.1, 1.5])
def test_strength_outside_zero_to_one_is_refused(strength):
    first, t = _stroke(6000.0, 0.5)
    i0 = cp._phase_currents([first.current] * Q, ANGLES, t.theta, TAU, Q)
    psi, _ = cp.map_values(t, ANGLES, i0)
    with pytest.raises(ValueError, match="strength"):
        jt.joint_stroke(t, ANGLES, psi, i0, cp.map_l_inc(t, ANGLES, i0), rpm=6000.0, bus_voltage=VOLTS,
                        resistance=R, theta_on=first.theta_on, theta_off=first.theta_off, strength=strength)


def test_real_overlap_point_is_valid_at_half_strength_only():
    # Pass 1 of study F's design 15aa at base speed (all-phase FE state saved by the LattePanda, 2026-12-18): the full
    # joint model needs more than the current limit after turn-off on a stroke that is not a single pulse; at half
    # strength the stroke is valid.
    z = np.load(Path(__file__).parents[2] / "docs/validation/coupling/overlap-diag/15aa172262e9-s0-base.npz")
    t = drive._Tables(z["t_theta"], z["t_current"], z["t_psi"], z["t_torque"])
    kw = dict(rpm=float(z["rpm"]), bus_voltage=float(z["bus_voltage"]), resistance=float(z["resistance"]),
              theta_on=float(z["theta_on"]), theta_off=float(z["theta_off"]))
    full = jt.joint_stroke(t, z["angles"], z["psi"], z["current"], z["l_inc"], **kw)
    half = jt.joint_stroke(t, z["angles"], z["psi"], z["current"], z["l_inc"], strength=0.5, **kw)
    assert full.converged and full.beyond and not full.valid
    assert half.valid and half.converged and not half.beyond


def test_terminal_flux_is_the_recorded_last_step_even_when_not_exactly_periodic(monkeypatch):
    first, t = _stroke(6000., 0.7)
    run = jt._Model.run_period
    seen = []

    def capture(self, x, record=False):
        result = run(self, x, record)
        if record:
            seen.append(result[0].copy())
        return result

    monkeypatch.setattr(jt._Model, "run_period", capture)
    trace = _no_coupling(t, first, 6000.)
    np.testing.assert_array_equal(trace.end_psi, seen[0])
    assert not np.shares_memory(trace.end_psi, trace.psi)
