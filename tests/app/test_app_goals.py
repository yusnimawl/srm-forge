"""Stage-2 goal values on the synthetic map: the coupled stroke is replaced by a stand-in that scales the uncoupled
stroke by a known coupling factor, so the bookkeeping (goal torque, power and ripple, the hard minimum, the
reasons, the current headroom) is checked against hand numbers without a field solve."""
import dataclasses
import math
from concurrent.futures.process import BrokenProcessPool
from unittest import mock

import numpy as np
import pytest
from conftest import make_8_6
from goal_fixtures import candidate, evaluate_with, make_req, raw_map, run_eval

from srmapp import goals as gl
from srmapp.sizing.stage1 import stage1
from srmapp.turns import ScanCancelled, lowest_l_inc, ripple_half
from srmcore.model.errors import WorkerCrashed


@pytest.fixture(scope="module")
def plain():
    return run_eval(make_req())


def test_goal_points_are_base_torque_and_top_power():
    (b, rb, tb), (t, rt, tt) = gl.goal_points(make_req())
    assert (b, rb, tb) == ("base", 3000.0, 3.2)
    assert (t, rt) == ("top", 6000.0) and tt == pytest.approx(1000.0 / (6000 * 2 * math.pi / 60))


def test_no_goals_is_the_plain_evaluation(plain):
    assert plain.goals is None and plain.sweep == () and plain.id == "c0"


def test_zero_coupling_keeps_the_envelope_and_the_uncoupled_ripple(plain):
    e = evaluate_with(factor=0.0)
    g = e.goals
    assert e.id == "c0-s0" and g.cross_section == "c0" and g.stack_index == 0 and e.sweep == ()
    at_base = int(np.argmin(np.abs(e.envelope.speeds_rpm - 3000.0)))
    assert g.torque_base_nm == e.envelope.torque[at_base] and g.power_top_w == e.envelope.power[-1]
    assert g.ripple == max(g.ripple_base, g.ripple_top) and g.ripple == g.ripple_uncoupled
    assert g.coupling_rel_base == 0.0 and g.coupling_from == "own" and g.coupling_passes == 2
    assert g.meets and g.reason == "" and e.feasible == plain.feasible
    # the goal numbers leave the rest of the evaluation as it was
    assert (e.torque_ratio, e.power_ratio, e.mass_kg, e.winding) == (plain.torque_ratio, plain.power_ratio, plain.mass_kg, plain.winding)


def test_em_coupling_is_the_change_over_the_em_torque():
    # shaft 9.5 coupled against 10 uncoupled with 1.2 loss torque: EM 10.7 against 11.2
    assert gl.em_coupling(9.5, 10.0, 1.2) == pytest.approx(-0.5 / 11.2, rel=1e-15)
    assert gl.em_coupling(10.0, 10.0, 1.2) == 0.0
    assert math.isnan(gl.em_coupling(1.0, -1.2, 1.2))


def test_coupling_factor_scales_the_em_envelope_by_the_em_change():
    e0, e = evaluate_with(factor=0.0), evaluate_with(factor=-0.05, ripple_factor=1.5)
    base, top = e.goals.points
    # the stand-in's shaft torque is the uncoupled one x 0.95; the envelope is EM torque, so it moves by the
    # same N·m over the uncoupled EM torque (shaft + 12 % of the required as the loss torque)
    for p, loss in ((base, 0.12 * 3.2), (top, 0.12 * 1000.0 / (6000 * 2 * math.pi / 60))):
        assert p.coupling_rel == -0.05
        assert p.coupling_em_rel == pytest.approx(-0.05 * p.torque_uncoupled_nm / (p.torque_uncoupled_nm + loss),
                                                  rel=1e-12)
    assert e.goals.coupling_rel_base == -0.05 and e.goals.coupling_rel_top == -0.05   # shown as shaft change
    assert e.goals.torque_base_nm == pytest.approx(e0.goals.torque_base_nm * (1 + base.coupling_em_rel), rel=1e-12)
    assert e.goals.power_top_w == pytest.approx(e0.goals.power_top_w * (1 + top.coupling_em_rel), rel=1e-12)
    assert e.goals.ripple == pytest.approx(1.5 * e0.goals.ripple, rel=1e-12)
    assert e.goals.ripple_uncoupled == e0.goals.ripple_uncoupled


def test_coupled_torque_below_the_margin_makes_the_design_infeasible():
    e0 = evaluate_with(factor=0.0)
    assert e0.feasible
    worst = min(e0.goals.torque_base_nm / 3.2, e0.goals.power_top_w / 1000.0)
    # a shaft factor whose EM change brings the worse goal ratio to 0.99 at margin 1.0 (or below, at the other point)
    loss = (0.12 * 3.2, 0.12 * 1000.0 / (6000 * 2 * math.pi / 60))
    scale = max((p.torque_uncoupled_nm + x) / p.torque_uncoupled_nm for p, x in zip(e0.goals.points, loss))
    e = evaluate_with(factor=(0.99 / worst - 1) * scale)
    assert not e.feasible and not e.goals.meets
    assert e.goals.reason in ("coupled torque", "coupled power") and "stage-2 goals: coupled" in e.error


def test_unsettled_and_failed_solves_are_infeasible_with_their_reason():
    e = evaluate_with(unsettled=True)
    assert not e.feasible and e.goals.reason == "coupling unsettled at base" and e.goals.coupling_unsettled
    e = evaluate_with(error=ValueError("point did not converge"))
    assert not e.feasible and e.goals.reason == "coupled solve failed at base"
    assert "point did not converge" in e.goals.points[0].error


def test_cancel_inside_a_coupled_stroke_cancels_the_evaluation():
    e = evaluate_with(error=InterruptedError("stroke solve cancelled"))
    assert e.status == "cancelled"


def test_no_stroke_at_a_goal_point_fails_the_hard_minimum():
    real = gl.uncoupled_on_map

    def none_at_top(wm, m, bus, r, limit, rpm, *a, **k):
        return None if rpm == 6000.0 else real(wm, m, bus, r, limit, rpm, *a, **k)
    with mock.patch("srmapp.goals.uncoupled_on_map", none_at_top):
        e = evaluate_with()
    assert e.status == "ok" and not e.feasible
    assert not e.goals.meets and e.goals.reason == "no stroke at top" and math.isnan(e.goals.torque_base_nm)


def test_current_headroom_is_the_ripple_limited_current_and_its_inductance():
    req = make_req(phase_current_a=110.0, switching_frequency_hz=400_000.0)
    e = evaluate_with(req=req)
    g, w = e.goals, e.winding
    assert g.i_ripple_limited_a == w.current < 110.0
    raw = raw_map(stage1(req, make_8_6()))
    from srmapp.turns import END_IMAGE_FACTOR
    from srmcore.maps.end_winding import end_winding_inductance, with_end_winding
    m = make_8_6()
    result = with_end_winding(raw, end_winding_inductance(m, image_factor=END_IMAGE_FACTOR))
    assert g.l_inc_min_h == lowest_l_inc(result, m, w, w.current) == ripple_half(result, m, w, req, w.current)[1]
    assert g.l_inc_min_h > 0


def test_goal_angles_snap_to_the_band_pitch():
    d = candidate().design
    a = gl.goal_angles(d, 60)
    assert 0 < len(a) <= 60 and np.all(np.diff(a) > 0) and a[-1] < 2 * math.pi / d.machine.n_rotor_poles


def test_stack_values_are_even_and_deduplicated():
    assert gl.stack_values([0.1], 0.2, 5) == pytest.approx([0.1, 0.125, 0.15, 0.175, 0.2])
    assert gl.stack_values([0.1], 0.2, 5)[-1] == 0.2
    assert gl.stack_values([0.1], 0.1, 5) == [0.1] and gl.stack_values([0.1], 0.2, 1) == [0.1]


def test_nearest_coupled_stack_prefers_the_shorter_on_a_tie():
    stacks = [0.10, 0.12, 0.14, 0.16]
    assert gl.nearest(1, [0, 2], stacks) == 0 and gl.nearest(3, [0, 2], stacks) == 2 and gl.nearest(1, [], stacks) is None


def test_goal_settings_refuse_bad_values():
    with pytest.raises(ValueError):
        gl.GoalSettings(stacks=0)
    with pytest.raises(ValueError):
        gl.GoalSettings(couple="some")
    assert dataclasses.is_dataclass(gl.Goals)


def _failing_solve(exc):
    def factory(static, ref, w, m):
        raise exc
    return factory


def test_a_failing_solve_set_up_fails_the_evaluation_and_is_logged(caplog):
    # the mesh or solver set-up of the all-phase solve runs outside the per-point guard
    with caplog.at_level("ERROR", logger="srmapp.evaluate"):
        e = run_eval(make_req(), goals=gl.GoalSettings(stacks=1, couple="all"),
                     coupled_solve=_failing_solve(RuntimeError("mesh failed")))
    assert e.status == "RuntimeError" and "mesh failed" in e.error and not e.feasible
    assert any("goals of candidate c0" in r.getMessage() and r.exc_info for r in caplog.records)


@pytest.mark.parametrize("exc", [MemoryError(), BrokenProcessPool("pool broke"), WorkerCrashed([0])])
def test_a_transient_failure_inside_a_point_reaches_the_batch_boundary(exc):
    # a transient failure is not the design's fault: it fails the evaluation with its own status, which the
    # study layer knows as transient, instead of marking one goal point failed
    e = evaluate_with(error=exc)
    assert e.status == type(exc).__name__ and not e.feasible and e.goals is None


def test_scan_cancelled_in_the_goals_step_cancels_the_evaluation():
    e = run_eval(make_req(), goals=gl.GoalSettings(stacks=1, couple="all"),
                 coupled_solve=_failing_solve(ScanCancelled()))
    assert e.status == "cancelled"


def test_coupled_meets_is_unknown_without_any_coupled_stroke():
    from srmapp.study import goal_fields
    assert gl.Goals("c0", 0, 0.1, coupling_from="own", meets=True).coupled_meets is True
    assert gl.Goals("c0", 1, 0.1, coupling_from="s0", meets=False, reason="coupled torque").coupled_meets is False
    assert gl.Goals("c0", 0, 0.1, meets=False, reason="no stroke at top").coupled_meets is False
    # no own or carried stroke: the numbers are the uncoupled ones, so the coupled verdict is unknown
    assert gl.Goals("c0", 0, 0.1, coupling_from="", meets=True).coupled_meets is None
    with mock.patch("srmapp.goals.before_coupling_front", return_value=[]):
        e = evaluate_with(goals=gl.GoalSettings(stacks=1))
    assert e.goals.coupling_from == "" and goal_fields(e.goals)["coupled_meets"] is None
    assert goal_fields(evaluate_with().goals)["coupled_meets"] is True


def test_single_pulse_is_out_of_the_goal_settings_repr():
    assert repr(gl.GoalSettings()) == "GoalSettings(stacks=5, couple='pareto', max_passes=4, n_angles=60)"
    assert repr(gl.GoalSettings(single_pulse=True)) == repr(gl.GoalSettings())
    assert gl.GoalSettings(single_pulse=True) != gl.GoalSettings()


def test_phases_on_counts_the_phases_above_a_tenth_of_the_limit():
    from types import SimpleNamespace
    currents = np.array([[10.0, 0.0, 0.0], [10.0, 1.1, 0.0], [10.0, 0.9, 5.0], [0.0, 0.0, 0.0]])
    assert gl.phases_on(SimpleNamespace(currents=currents), 10.0) == (1 + 2 + 2 + 0) / 4


def test_goals_report_the_phase_overlap(plain):
    e = evaluate_with()
    g = e.goals
    assert not g.single_pulse
    q = e.design.machine.n_phases
    for v in (g.phases_on_base, g.phases_on_top):
        assert 0 < v <= q


def _single_pulse_eval(**kw):
    seen = []
    real = gl.uncoupled_on_map

    def spy(*a, **k):
        seen.append(k.get("continuous", True))
        return real(*a, **k)
    with mock.patch("srmapp.goals.uncoupled_on_map", spy):
        e = evaluate_with(goals=gl.GoalSettings(stacks=1, single_pulse=True), **kw)
    return e, seen


def test_single_pulse_goals_choose_single_pulses_everywhere():
    e, seen = _single_pulse_eval()
    assert seen and not any(seen)                     # every uncoupled goal stroke is a single pulse
    assert e.goals.single_pulse
    np.testing.assert_array_equal(e.envelope.torque, e.envelope.torque_single_pulse)
    assert all(s.single_pulse or not s.feasible for s in e.scan)
    both = evaluate_with()
    by_turns = {(s.winding.turns, s.winding.paths): s for s in both.scan}
    for s in e.scan:
        assert s.power_ratio <= by_turns[(s.winding.turns, s.winding.paths)].power_ratio


def test_single_pulse_uncoupled_stroke_starts_from_zero_flux():
    from srmapp.drive.coupled import uncoupled_on_map, winding_map
    e, _ = _single_pulse_eval()
    req, w, ref = make_req(), e.winding, candidate().design
    wm = winding_map(raw_map(stage1(req, make_8_6())), ref, w)
    angles = gl.goal_angles(ref, 60)
    got = [uncoupled_on_map(wm, ref.machine, req.bus_voltage_v, w.resistance, w.current, rpm, t, angles, continuous=False)
           for _, rpm, t in gl.goal_points(req)]
    assert any(u is not None for u in got)
    assert all(u.first.psi_on == 0 for u in got if u is not None)


def test_single_pulse_refuses_a_rated_evaluation():
    stage = stage1(make_req(), make_8_6())
    from srmapp.evaluate import evaluate_stage2
    with pytest.raises(ValueError, match="single-pulse"):
        evaluate_stage2(candidate(), make_req(), stage, thermal=True, goals=gl.GoalSettings(single_pulse=True))


@pytest.mark.parametrize("flags", [dict(thermal=True), dict(thermal=False, loss_only=True)])
def test_search_settings_refuse_single_pulse_with_rating_or_loss_proxy(flags):
    from srmapp.pipeline import SearchSettings
    with pytest.raises(ValueError, match="single-pulse"):
        SearchSettings(goals=gl.GoalSettings(single_pulse=True), **flags)
    SearchSettings(goals=gl.GoalSettings(single_pulse=True), thermal=False, loss_only=False)


def test_goal_settings_take_up_to_16_passes():
    assert gl.GoalSettings(max_passes=12).max_passes == 12
    with pytest.raises(ValueError):
        gl.GoalSettings(max_passes=17)
