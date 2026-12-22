"""Coupled stroke on a synthetic map with an injected all-phase solve (no FE): the own-flux tables plus a known
mutual flux, so the iteration, the shaft-torque bookkeeping and the scaling are checked against hand numbers."""
import dataclasses
import math

import numpy as np
import pytest
from conftest import make_8_6
from map_fixtures import synthetic_map

from srmapp.drive import coupled as cp
from srmapp.drive import envelope as drive
from srmapp.sizing.winding import Winding
from srmapp.stack import RATED_ALLOWANCE
from srmapp.turns import END_IMAGE_FACTOR, rescale_turns, turns_scale
from srmcore.maps.end_winding import end_winding_inductance, with_end_winding
from srmcore.maps.stroke import StrokeValues
from srmcore.model.design import Design, MeshSettings

MACHINE = make_8_6()
TAU = 2 * math.pi / MACHINE.n_rotor_poles
VOLTS, R, LIMIT = 100.0, 0.1, 20.0
RESULT = synthetic_map(n_angles=24, psi_sat=0.04)
ANGLES = np.arange(60) * TAU / 60


def _required(rpm, share=0.5):
    env = drive.envelope(RESULT, MACHINE, VOLTS, R, [rpm], current_limit=LIMIT)
    return share * float(env.torque[0]) / (1 + RATED_ALLOWANCE)


def _fake(rpm, required, mutual=lambda a, i: 0.0, torque_factor=1.0, calls=None, mutual_l=None):
    """An all-phase solve: the map's own flux of every phase plus `mutual(angles, currents)`, and the map's summed
    torque times `torque_factor`. With `mutual_l` (q, q), the mutual flux is linear with that matrix and the solve
    gives the incremental inductance, the map's own on the diagonal plus `mutual_l`; without it none (the coupled
    stroke then takes the map's own)."""
    capped = drive.capped_map(RESULT, LIMIT)
    first = drive.min_copper_stroke(capped, MACHINE, VOLTS, R, rpm, required * (1 + RATED_ALLOWANCE))
    t = drive._tables(capped, TAU, first.current_limit, drive.N_THETA)

    def solve(angles, currents, start):
        if calls is not None:
            calls.append((currents.copy(), start))
        psi, torque = cp.map_values(t, angles, currents)
        l_inc = None if mutual_l is None else cp.map_l_inc(t, angles, currents) + mutual_l
        return StrokeValues(angles, psi + mutual(angles, currents), torque * torque_factor, np.zeros((len(angles), 3)),
                            l_inc)
    return solve


def _ring(m, scale=(1.0, 1.0, 1.0, 1.0)):
    """The matrix of the neighbour mutual flux m·(i_{j-1} + i_{j+1}), row j scaled by scale[j]."""
    eye = np.eye(4)
    return m * np.asarray(scale)[:, None] * (np.roll(eye, 1, axis=1) + np.roll(eye, -1, axis=1))


def _neighbours(m):
    return lambda a, i: m * (np.roll(i, 1, axis=1) + np.roll(i, -1, axis=1))


def _run(rpm, solve, required, **kw):
    return cp.coupled_on_map(RESULT, MACHINE, VOLTS, R, LIMIT, rpm, required, solve, ANGLES, **kw)


@pytest.mark.parametrize("rpm", [3000.0, 9000.0])
def test_no_mutual_flux_gives_no_coupling_in_one_pass(rpm):
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req), req)
    assert c.passes == 1 and c.last_change < cp.COUPLING_TOL and c.flux_residual == 0.0 and not c.unsettled
    assert c.coupling_rel == 0.0 and c.torque_coupled_nm == c.torque_uncoupled_nm
    assert c.i_rms == c.i_rms_uncoupled and np.all(c.mutual_flux == 0.0) and np.all(c.mutual == 0.0)
    # every phase carries phase A's current shifted by its stroke angle (15 of the 60 stroke angles)
    for j in range(MACHINE.n_phases):
        np.testing.assert_allclose(c.currents[:, j], np.roll(c.current, 15 * j), rtol=0, atol=1e-12 * c.i_peak)
    np.testing.assert_allclose(c.i_rms_phases, c.i_rms, rtol=1e-12)
    assert c.ripple_coupled == c.ripple_uncoupled and c.torque_first_pass_nm == c.torque_coupled_nm


def test_constant_mutual_flux_leaves_the_current():
    # Only the change of the mutual flux along the stroke enters the voltage equation, so the first pass settles at
    # the drive model's currents. Its flux residual (the solve against the map's own flux, which misses the
    # constant) is reported but does not hold the first pass back.
    rpm = 6000.0
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req, mutual=lambda a, i: 3e-3, mutual_l=np.zeros((4, 4))), req)
    assert c.passes == 1 and not c.unsettled and c.last_change < cp.COUPLING_TOL
    assert c.flux_residual > cp.FLUX_TOL and abs(c.coupling_rel) < cp.COUPLING_TOL
    assert c.i_rms == pytest.approx(c.i_rms_uncoupled, rel=cp.COUPLING_TOL)
    np.testing.assert_allclose(c.mutual_flux, 3e-3, rtol=1e-12)


SAT02 = synthetic_map(n_angles=24, psi_sat=0.02)
SAT015 = synthetic_map(n_angles=48, psi_sat=0.015, currents=np.linspace(0, 20, 41))


@pytest.mark.parametrize("result", [SAT02, SAT015], ids=["sat02", "sat015"])
@pytest.mark.parametrize("rpm", [3000.0, 6000.0, 12000.0, 20000.0])
@pytest.mark.parametrize("share", [0.5, 0.9])
def test_solve_equal_to_the_map_settles_in_one_pass_on_a_saturated_map(result, rpm, share):
    # A solve that returns the map's own flux and incremental inductance has no coupling: the first pass settles at
    # the drive model's stroke of every phase, however sharply the map saturates between the stroke angles.
    env = drive.envelope(result, MACHINE, VOLTS, R, [rpm], current_limit=LIMIT)
    req = share * float(env.torque[0]) / (1 + RATED_ALLOWANCE)
    capped = drive.capped_map(result, LIMIT)
    first = drive.min_copper_stroke(capped, MACHINE, VOLTS, R, rpm, req * (1 + RATED_ALLOWANCE))
    t = drive._tables(capped, TAU, first.current_limit, drive.N_THETA)

    def solve(angles, currents, start):
        psi, torque = cp.map_values(t, angles, currents)
        return StrokeValues(angles, psi, torque, None, cp.map_l_inc(t, angles, currents))

    c = cp.coupled_on_map(result, MACHINE, VOLTS, R, LIMIT, rpm, req, solve, ANGLES)
    assert c.passes == 1 and not c.unsettled and abs(c.coupling_rel) < cp.COUPLING_TOL
    table = np.arange(drive.N_THETA - 1) * TAU / (drive.N_THETA - 1)
    for j in range(4):
        fixed = np.interp(ANGLES - j * TAU / 4, table, first.current, period=TAU)
        assert _rms(c.currents[:, j] - fixed) < 1e-3 * _rms(fixed), j


def _rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def test_shaft_torque_takes_the_constant_loss_torque_off():
    rpm, eps = 6000.0, 0.03
    req = _required(rpm)
    base = _run(rpm, _fake(rpm, req), req)
    c = _run(rpm, _fake(rpm, req, torque_factor=1 + eps), req)
    assert c.em_nm == pytest.approx(req * (1 + RATED_ALLOWANCE), rel=1e-15)
    assert c.loss_torque_nm == pytest.approx(req * RATED_ALLOWANCE, rel=1e-15)
    em_mean = base.torque_uncoupled_nm + base.loss_torque_nm
    assert c.coupling_rel == pytest.approx(eps * em_mean / base.torque_uncoupled_nm, rel=1e-10)
    np.testing.assert_allclose(c.torque, (base.torque_uncoupled + base.loss_torque_nm) * (1 + eps) - c.loss_torque_nm,
                               rtol=1e-12)
    assert c.ripple_coupled == pytest.approx(cp.ripple(c.torque), rel=1e-15)
    assert c.torque_drive_nm >= req - 1e-12      # the drive's own stroke meets the EM torque on its table


def test_mutual_flux_moves_the_current_and_settles():
    rpm = 6000.0
    req = _required(rpm)
    calls = []
    c = _run(rpm, _fake(rpm, req, mutual=_neighbours(2e-4), mutual_l=_ring(2e-4), calls=calls), req)
    assert 1 < c.passes <= cp.MAX_PASSES and not c.unsettled and c.last_change < cp.COUPLING_TOL
    assert c.i_rms != c.i_rms_uncoupled and abs(c.coupling_rel) > 1e-3
    # later passes start from the previous pass's node vectors
    assert calls[0][1] is None and all(s is not None for _, s in calls[1:])
    # the settled current reproduces itself: one more re-run with its mutual flux moves it by less than the tolerance
    capped = drive.capped_map(RESULT, LIMIT)
    offset = np.interp(np.linspace(0, TAU, drive.N_THETA), ANGLES, c.mutual_flux, period=TAU)
    again = drive.fixed_stroke(capped, MACHINE, VOLTS, R, rpm, c.theta_on, c.theta_off, c.current_limit,
                               flux_offset=offset)
    back = np.interp(ANGLES, np.arange(drive.N_THETA - 1) * TAU / (drive.N_THETA - 1), again.current, period=TAU)
    assert np.sqrt(np.mean((back - c.current) ** 2)) / c.i_rms < 2 * cp.COUPLING_TOL


def test_aiding_and_opposing_mutual_flux_move_torque_in_opposite_directions():
    rpm = 6000.0
    req = _required(rpm)
    up = _run(rpm, _fake(rpm, req, mutual=_neighbours(2e-4), mutual_l=_ring(2e-4)), req)
    down = _run(rpm, _fake(rpm, req, mutual=_neighbours(-2e-4), mutual_l=_ring(-2e-4)), req)
    assert up.coupling_rel > 0 > down.coupling_rel


def test_unsettled_when_the_passes_run_out():
    rpm = 6000.0
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req, mutual=_neighbours(2e-4), mutual_l=_ring(2e-4)), req, max_passes=1)
    assert c.passes == 1 and c.unsettled and c.last_change >= cp.COUPLING_TOL


def test_symmetric_mutual_flux_has_no_asymmetry():
    rpm = 6000.0
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req, mutual=_neighbours(2e-4)), req)
    assert c.mutual_asymmetry < 1e-9


def _per_phase(m, x):
    """Neighbour mutual flux m·(i_{j-1} + i_{j+1}) scaled by 1 + x on phase B and 1 - x on phase D."""
    scale = np.array([1.0, 1.0 + x, 1.0, 1.0 - x])
    return lambda a, i: m * (np.roll(i, 1, axis=1) + np.roll(i, -1, axis=1)) * scale


def _phase_frame(values, j):
    """Phase j's trace at the stroke angles moved to phase A's frame on the drive table angles."""
    grid = np.linspace(0, TAU, drive.N_THETA)
    return np.interp(grid + j * TAU / 4, ANGLES, values, period=TAU)


def test_phase_dependent_mutual_flux_gives_each_phase_its_own_current():
    rpm, m = 6000.0, 2e-4
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req, mutual=_per_phase(m, 0.5), mutual_l=_ring(m, (1, 1.5, 1, 0.5))), req)
    assert 1 < c.passes <= cp.MAX_PASSES and not c.unsettled and c.last_change < cp.COUPLING_TOL
    assert c.mutual_asymmetry > 0.01
    assert c.currents.shape == (ANGLES.size, 4) and c.mutual.shape == (ANGLES.size, 4)
    np.testing.assert_array_equal(c.current, c.currents[:, 0])
    np.testing.assert_array_equal(c.mutual_flux, c.mutual[:, 0])
    assert c.i_rms == c.i_rms_phases.max() and c.i_peak == np.abs(c.currents).max()
    # more aiding mutual flux raises the current of a symmetric run, so phase B (more) rises above A and D (less)
    # falls below it
    lo = _run(rpm, _fake(rpm, req, mutual=_neighbours(m), mutual_l=_ring(m)), req)
    hi = _run(rpm, _fake(rpm, req, mutual=_neighbours(1.5 * m), mutual_l=_ring(1.5 * m)), req)
    assert hi.i_rms > lo.i_rms
    rms_a, rms_b, _, rms_d = c.i_rms_phases
    assert rms_b > rms_a * (1 + 1e-3) and rms_d < rms_a * (1 - 1e-3)
    # the settled state reproduces itself: each phase's re-run with its own mutual flux moves it by less than the
    # tolerance
    capped = drive.capped_map(RESULT, LIMIT)
    table = np.arange(drive.N_THETA - 1) * TAU / (drive.N_THETA - 1)
    for j in range(4):
        again = drive.fixed_stroke(capped, MACHINE, VOLTS, R, rpm, c.theta_on, c.theta_off, c.current_limit,
                                   flux_offset=_phase_frame(c.mutual[:, j], j))
        back = np.interp(ANGLES - j * TAU / 4, table, again.current, period=TAU)
        assert again.valid
        assert np.sqrt(np.mean((back - c.currents[:, j]) ** 2)) / c.i_rms_phases[j] < 2 * cp.COUPLING_TOL


def test_symmetric_mutual_flux_keeps_the_phases_equal():
    rpm = 6000.0
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req, mutual=_per_phase(2e-4, 0.0), mutual_l=_ring(2e-4)), req)
    np.testing.assert_allclose(c.i_rms_phases, c.i_rms_phases[0], rtol=1e-12)


def test_out_of_reach_returns_none():
    assert _run(3000.0, lambda *a: None, 1e3) is None


def test_uncoupled_fe_sums_the_phase_a_alone_solve():
    rpm = 6000.0
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req), req, uncoupled_fe=True)
    # the fake's phase-A-alone torque summed over the shifted phases is the map's uncoupled torque
    assert c.torque_uncoupled_fe_nm == pytest.approx(c.torque_uncoupled_nm, rel=1e-9)


def test_flux_offset_none_and_zero_are_identical():
    capped = drive.capped_map(RESULT, LIMIT)
    for rpm in (300.0, 6000.0, 12000.0):
        first = drive.min_copper_stroke(capped, MACHINE, VOLTS, R, rpm, _required(rpm) * (1 + RATED_ALLOWANCE))
        a = drive.fixed_stroke(capped, MACHINE, VOLTS, R, rpm, first.theta_on, first.theta_off, first.current_limit)
        b = drive.fixed_stroke(capped, MACHINE, VOLTS, R, rpm, first.theta_on, first.theta_off, first.current_limit,
                               flux_offset=np.zeros(drive.N_THETA))
        assert np.array_equal(a.current, b.current) and np.array_equal(a.psi, b.psi)
        assert a.torque_avg == b.torque_avg and a.i_rms == b.i_rms and a.psi_on == b.psi_on
        assert np.array_equal(a.current, first.current) and a.torque_avg == first.torque_avg


def test_flux_offset_shape_checked():
    with pytest.raises(ValueError, match="flux_offset"):
        drive.fixed_stroke(RESULT, MACHINE, VOLTS, R, 3000.0, 0.6, 0.9, LIMIT, flux_offset=np.zeros(5))


REF = Design(machine=make_8_6().model_copy(update={"turns_per_pole": 10}), mesh=MeshSettings(preset="screening"))
WINDING = Winding(turns=30, strands=1, copper_area=1e-6, current=8.0, resistance=0.2, copper_mass=1.0, wire=None,
                  paths=2)


def test_winding_map_is_the_stage_two_map():
    raw = synthetic_map(n_angles=24)
    expected = rescale_turns(with_end_winding(raw, end_winding_inductance(REF.machine, image_factor=END_IMAGE_FACTOR)),
                             turns_scale(REF.machine, WINDING))
    got = cp.winding_map(raw, REF, WINDING)
    assert np.array_equal(got.psi, expected.psi) and np.array_equal(got.currents, expected.currents)
    assert np.array_equal(got.torque_arkkio, expected.torque_arkkio)


def test_fe_solve_scales_turns_stack_and_end_winding(monkeypatch):
    target = REF.machine.model_copy(update={"stack_length": 1.5 * REF.machine.stack_length})
    seen = {}

    def fake_values(static, design, angles, currents, **kw):
        seen["design"], seen["currents"], seen["with_l_inc"] = design, currents, kw.get("with_l_inc")
        l_inc = np.broadcast_to(np.array([[3e-4, 1e-5, 0, 2e-5], [1e-5, 3e-4, 1e-5, 0], [0, 1e-5, 3e-4, 1e-5],
                                          [2e-5, 0, 1e-5, 3e-4]]), (len(angles), 4, 4))
        return StrokeValues(angles, np.full(currents.shape, 2e-3), np.full(len(angles), 0.4), None, l_inc)

    monkeypatch.setattr(cp, "stroke_values", fake_values)
    solve = cp.fe_solve(None, REF, WINDING, target)
    angles = np.array([0.1, 0.2])
    currents = np.array([[1.0, 2.0, 0.0, 0.5], [3.0, 0.0, 1.0, 0.0]])
    v = solve(angles, currents, None)
    k = 30 / (2 * 10)
    l_end = end_winding_inductance(target, image_factor=END_IMAGE_FACTOR)
    assert seen["design"] is REF
    np.testing.assert_allclose(seen["currents"], currents * k, rtol=1e-15)
    np.testing.assert_allclose(v.psi, k * 1.5 * 2e-3 + k * k * l_end * currents, rtol=1e-14)
    np.testing.assert_allclose(v.torque, 1.5 * 0.4, rtol=1e-15)
    # L_inc is the derivative of that flux in the phase current: k² (stack ratio x L_inc + L_end on the diagonal)
    assert seen["with_l_inc"] is True
    expected = k * k * (1.5 * np.array([[3e-4, 1e-5, 0, 2e-5], [1e-5, 3e-4, 1e-5, 0], [0, 1e-5, 3e-4, 1e-5],
                                        [2e-5, 0, 1e-5, 3e-4]]) + l_end * np.eye(4))
    np.testing.assert_allclose(v.l_inc, np.broadcast_to(expected, (2, 4, 4)), rtol=1e-14)


def test_fe_solve_l_inc_is_the_derivative_of_its_flux(monkeypatch):
    # A saturating all-phase flux of the coil currents: the L_inc the solve returns equals a central difference of
    # the flux it returns in the phase currents.
    target = REF.machine.model_copy(update={"stack_length": 1.5 * REF.machine.stack_length})
    coupling = np.array([[1.0, 0.2, 0.0, 0.1], [0.2, 1.0, 0.2, 0.0], [0.0, 0.2, 1.0, 0.2], [0.1, 0.0, 0.2, 1.0]])
    a, b = 4e-3, 6.0

    def fake_values(static, design, angles, currents, **kw):
        u = currents @ coupling.T
        psi = a * np.tanh(u / b)
        l_inc = (a / b) / np.cosh(u / b)[:, :, None] ** 2 * coupling[None, :, :]
        return StrokeValues(angles, psi, np.zeros(len(angles)), None, l_inc if kw.get("with_l_inc") else None)

    monkeypatch.setattr(cp, "stroke_values", fake_values)
    solve = cp.fe_solve(None, REF, WINDING, target)
    angles = np.array([0.1, 0.2])
    currents = np.array([[3.0, 9.0, 0.5, 6.0], [12.0, 0.0, 4.0, 1.0]])
    v = solve(angles, currents, None)
    h = 1e-4
    for m in range(4):
        e = np.zeros(4)
        e[m] = h
        up, down = solve(angles, currents + e, None).psi, solve(angles, currents - e, None).psi
        np.testing.assert_allclose(v.l_inc[:, :, m], (up - down) / (2 * h), rtol=1e-6, atol=1e-12)


def test_fe_solve_refuses_a_machine_that_differs_beyond_the_stack():
    with pytest.raises(ValueError, match="stack_length"):
        cp.fe_solve(None, REF, WINDING, REF.machine.model_copy(update={"air_gap": REF.machine.air_gap * 1.1}))


def _cross_saturating(rpm, required, kappa):
    """An all-phase solve with cross-saturation: phase j's flux is its own map flux times h_j = 1 / (1 + κ Σ_{m≠j}
    (i_m / LIMIT)²) (the other phases saturate its path), with the exact incremental inductance of that flux and the
    map's summed torque times the mean h."""
    capped = drive.capped_map(RESULT, LIMIT)
    first = drive.min_copper_stroke(capped, MACHINE, VOLTS, R, rpm, required * (1 + RATED_ALLOWANCE))
    t = drive._tables(capped, TAU, first.current_limit, drive.N_THETA)
    q = MACHINE.n_phases

    def solve(angles, currents, start):
        own, torque = cp.map_values(t, angles, currents)
        own_l = np.diagonal(cp.map_l_inc(t, angles, currents), axis1=1, axis2=2)
        x = currents / LIMIT
        h = 1 / (1 + kappa * (np.sum(x ** 2, axis=1, keepdims=True) - x ** 2))
        l_inc = -2 * kappa * (own * h ** 2)[:, :, None] * x[:, None, :] / LIMIT
        idx = np.arange(q)
        l_inc[:, idx, idx] = h * own_l
        return StrokeValues(angles, own * h, torque * h.mean(axis=1), np.zeros((len(angles), 3)), l_inc)
    return solve


def test_strong_cross_saturation_steps_the_coupling_up_and_settles():
    # At 18000 r/min the stroke overlaps its neighbours; with κ = 2 the full joint model on the drive model's currents
    # needs more than the current limit after turn-off (no valid stroke), so the first pass runs at a reduced coupling
    # strength and the later passes reach the full model and settle.
    rpm = 18000.0
    req = _required(rpm, 0.98)
    c = _run(rpm, _cross_saturating(rpm, req, 2.0), req, max_passes=8)
    assert not c.unsettled and c.strength == 1.0 and c.passes > 1
    assert c.last_change < cp.COUPLING_TOL and c.flux_residual < cp.FLUX_TOL and c.coupling_rel < 0


def test_a_pass_at_reduced_strength_never_settles(monkeypatch):
    # The full joint model never gives a valid stroke here (forced): every pass steps at a reduced strength, so the
    # stroke stays unsettled however small its change.
    real = cp.joint_stroke

    def full_invalid(*a, strength=1.0, **kw):
        tr = real(*a, strength=strength, **kw)
        return tr if strength < 1.0 else dataclasses.replace(tr, valid=False)
    monkeypatch.setattr(cp, "joint_stroke", full_invalid)
    rpm = 6000.0
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req), req, max_passes=3)
    assert c.unsettled and c.passes == 3 and c.strength < 1.0 and math.isfinite(c.last_change)


def test_reduced_strength_climbs_back_towards_full_between_passes(monkeypatch):
    # The full model is forced invalid and every reduced strength is valid: the first pass steps only part way down
    # (0.875), and each pass after a reduced one tries part of the way to full first, so the kept strength climbs
    # 0.875, 0.9375, 0.96875 and does not stay at the first step.
    real, kept = cp.joint_stroke, []

    def full_invalid(*a, strength=1.0, **kw):
        tr = real(*a, strength=strength, **kw)
        if strength == 1.0:
            return dataclasses.replace(tr, valid=False)
        kept.append(strength)
        return tr
    monkeypatch.setattr(cp, "joint_stroke", full_invalid)
    rpm = 6000.0
    req = _required(rpm)
    c = _run(rpm, _fake(rpm, req), req, max_passes=3)
    assert kept == [0.875, 0.9375, 0.96875] and c.strength == 0.96875 and c.unsettled


def test_strengths_tried_after_full_and_after_a_reduced_pass():
    assert cp._strengths(1.0) == (1.0, 0.875, 0.75, 0.5, 0.25)
    assert cp._strengths(0.8125) == (1.0, 0.90625, 0.859375, 0.8125, 0.734375, 0.65625, 0.5, 0.25)
    assert cp._strengths(0.5) == (1.0, 0.75, 0.625, 0.5, 0.25)
    assert cp._strengths(0.25) == (1.0, 0.625, 0.4375, 0.25)


def test_settling_fixed_controls_does_not_repeat_the_minimum_copper_search(monkeypatch):
    rpm = 3000.0
    target = _required(rpm)
    base = cp.uncoupled_on_map(RESULT, MACHINE, VOLTS, R, LIMIT, rpm, target, ANGLES)
    solve = _fake(rpm, target)
    monkeypatch.setattr(cp, "min_copper_stroke", lambda *a, **kw: pytest.fail("unexpected search"))
    point = cp.settle_stroke(base, MACHINE, VOLTS, R, rpm, target, solve)
    assert point.required_nm == pytest.approx(target)
    assert point.theta_on == base.first.theta_on and point.theta_off == base.first.theta_off
    assert point.current_limit == base.first.current_limit
    assert point.strength == 1 and not point.unsettled
    assert point.torque_coupled_nm == pytest.approx(base.torque_nm)
    with pytest.raises(ValueError):
        cp.settle_stroke(base, MACHINE, VOLTS, R, rpm, target, solve, max_passes=0)
