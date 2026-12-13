"""Stage-2 goal values on the synthetic map: the coupled stroke is replaced by a stand-in that scales the uncoupled
stroke by a known coupling factor, so the bookkeeping (goal torque, power and ripple, the hard minimum, the
reasons, the current headroom) is checked against hand numbers without a field solve."""
import dataclasses
import math
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pytest
from conftest import make_8_6
from map_fixtures import inductance, synthetic_map

from srmapp import goals as gl
from srmapp.evaluate import evaluate_stage2
from srmapp.requirements import Requirements
from srmapp.sizing.generator import Candidate
from srmapp.sizing.stage1 import stage1
from srmapp.turns import choose_turns, lowest_l_inc, ripple_half
from srmcore.model.design import Design, MeshSettings

GOALS1 = gl.GoalSettings(stacks=1)
MAX_TURNS = 6


def _req(**kw):
    values = dict(peak_power_w=1000.0, peak_torque_nm=3.2, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    values.update(kw)
    return Requirements(**values)


def _cand():
    return Candidate("c0", Design(machine=make_8_6(), mesh=MeshSettings(preset="screening")))


def _fake_coupled(factor=0.0, ripple_factor=1.0, unsettled=False, error=None, calls=None):
    """A stand-in for `coupled_on_map`: the uncoupled stroke with its torque times 1 + factor."""
    def coupled(wm, m, bus, r, limit, rpm, t, solve, angles, *, allowance, max_passes):
        if calls is not None:
            calls.append((m.stack_length, rpm))
        if error is not None:
            raise error
        u = gl.uncoupled_on_map(wm, m, bus, r, limit, rpm, t, angles, allowance=allowance)
        return SimpleNamespace(torque_uncoupled_nm=u.torque_nm, ripple_uncoupled=u.ripple,
                               torque_coupled_nm=u.torque_nm * (1 + factor), ripple_coupled=u.ripple * ripple_factor,
                               coupling_rel=factor, passes=2, last_change=0.001, unsettled=unsettled)
    return coupled


_SCANS = {}


def _scan(result, machine, req, **kw):
    """The winding scan, once per (stack, requirements): the goal tests vary only the coupled stand-in."""
    key = (machine.stack_length, req.model_dump_json())
    if key not in _SCANS:
        _SCANS[key] = choose_turns(result, machine, req, **kw)
    return _SCANS[key]


def _raw(stage):
    """The synthetic map with an incremental inductance on the excited column (the ripple rule needs one)."""
    r = synthetic_map(n_angles=24, currents=np.linspace(0.0, stage.i_map, 9))
    l_inc = np.full(r.l_inc.shape, np.nan)
    l_inc[..., r.circuits.index(r.excited)] = inductance(r.angles)[:, None] + 0 * r.currents[None, :]
    return dataclasses.replace(r, l_inc=l_inc)


def _run(req, **kw):
    stage = stage1(req, make_8_6())
    raw = _raw(stage)
    with mock.patch("srmapp.evaluate.build_map", return_value=raw), mock.patch("srmapp.evaluate.choose_turns", _scan):
        return evaluate_stage2(_cand(), req, stage, max_turns=MAX_TURNS, thermal=False, margin=1.0, **kw)


def _evaluate(req=None, goals=GOALS1, **fake):
    with mock.patch("srmapp.goals.coupled_on_map", side_effect=_fake_coupled(**fake)):
        return _run(req or _req(), goals=goals, coupled_solve=lambda *a: None)


@pytest.fixture(scope="module")
def plain():
    return _run(_req())


def test_goal_points_are_base_torque_and_top_power():
    (b, rb, tb), (t, rt, tt) = gl.goal_points(_req())
    assert (b, rb, tb) == ("base", 3000.0, 3.2)
    assert (t, rt) == ("top", 6000.0) and tt == pytest.approx(1000.0 / (6000 * 2 * math.pi / 60))


def test_no_goals_is_the_plain_evaluation(plain):
    assert plain.goals is None and plain.sweep == () and plain.id == "c0"


def test_zero_coupling_keeps_the_envelope_and_the_uncoupled_ripple(plain):
    e = _evaluate(factor=0.0)
    g = e.goals
    assert e.id == "c0-s0" and g.cross_section == "c0" and g.stack_index == 0 and e.sweep == ()
    at_base = int(np.argmin(np.abs(e.envelope.speeds_rpm - 3000.0)))
    assert g.torque_base_nm == e.envelope.torque[at_base] and g.power_top_w == e.envelope.power[-1]
    assert g.ripple == max(g.ripple_base, g.ripple_top) and g.ripple == g.ripple_uncoupled
    assert g.coupling_rel_base == 0.0 and g.coupling_from == "own" and g.coupling_passes == 2
    assert g.meets and g.reason == "" and e.feasible == plain.feasible
    # the goal numbers leave the rest of the evaluation as it was
    assert (e.torque_ratio, e.power_ratio, e.mass_kg, e.winding) == (plain.torque_ratio, plain.power_ratio, plain.mass_kg, plain.winding)


def test_coupling_factor_scales_torque_power_and_ripple():
    e0, e = _evaluate(factor=0.0), _evaluate(factor=-0.05, ripple_factor=1.5)
    assert e.goals.torque_base_nm == pytest.approx(e0.goals.torque_base_nm * 0.95, rel=1e-12)
    assert e.goals.power_top_w == pytest.approx(e0.goals.power_top_w * 0.95, rel=1e-12)
    assert e.goals.ripple == pytest.approx(1.5 * e0.goals.ripple, rel=1e-12)
    assert e.goals.ripple_uncoupled == e0.goals.ripple_uncoupled


def test_coupled_torque_below_the_margin_makes_the_design_infeasible():
    e0 = _evaluate(factor=0.0)
    assert e0.feasible
    worst = min(e0.goals.torque_base_nm / 3.2, e0.goals.power_top_w / 1000.0)
    e = _evaluate(factor=0.99 / worst - 1)        # coupled worst ratio 0.99 at margin 1.0
    assert not e.feasible and not e.goals.meets
    assert e.goals.reason in ("coupled torque", "coupled power") and "stage-2 goals: coupled" in e.error


def test_unsettled_and_failed_solves_are_infeasible_with_their_reason():
    e = _evaluate(unsettled=True)
    assert not e.feasible and e.goals.reason == "coupling unsettled at base" and e.goals.coupling_unsettled
    e = _evaluate(error=ValueError("point did not converge"))
    assert not e.feasible and e.goals.reason == "coupled solve failed at base"
    assert "point did not converge" in e.goals.points[0].error


def test_cancel_inside_a_coupled_stroke_cancels_the_evaluation():
    e = _evaluate(error=InterruptedError("stroke solve cancelled"))
    assert e.status == "cancelled"


def test_no_stroke_at_a_goal_point_fails_the_hard_minimum():
    real = gl.uncoupled_on_map

    def none_at_top(wm, m, bus, r, limit, rpm, *a, **k):
        return None if rpm == 6000.0 else real(wm, m, bus, r, limit, rpm, *a, **k)
    with mock.patch("srmapp.goals.uncoupled_on_map", none_at_top):
        e = _evaluate()
    assert e.status == "ok" and not e.feasible
    assert not e.goals.meets and e.goals.reason == "no stroke at top" and math.isnan(e.goals.torque_base_nm)


def test_current_headroom_is_the_ripple_limited_current_and_its_inductance():
    req = _req(phase_current_a=110.0, switching_frequency_hz=400_000.0)
    e = _evaluate(req=req)
    g, w = e.goals, e.winding
    assert g.i_ripple_limited_a == w.current < 110.0
    raw = _raw(stage1(req, make_8_6()))
    from srmapp.turns import END_IMAGE_FACTOR
    from srmcore.maps.end_winding import end_winding_inductance, with_end_winding
    m = make_8_6()
    result = with_end_winding(raw, end_winding_inductance(m, image_factor=END_IMAGE_FACTOR))
    assert g.l_inc_min_h == lowest_l_inc(result, m, w, w.current) == ripple_half(result, m, w, req, w.current)[1]
    assert g.l_inc_min_h > 0


def test_goal_angles_snap_to_the_band_pitch():
    d = _cand().design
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
