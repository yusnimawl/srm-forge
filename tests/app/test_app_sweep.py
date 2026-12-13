"""Stack sweep (spec 7.3): every swept stack is the exact restack of the one map, with its own winding scan and goal
values; a stack off the cross-section's before-coupling Pareto set carries the nearest coupled stack's factor."""
from unittest import mock

import numpy as np
import pytest
from conftest import make_8_6
from goal_fixtures import fake_coupled, make_req, run_eval

from srmapp import goals as gl
from srmapp.sizing.generator import stack_top

TOP = stack_top(make_8_6(), None)
ALL = gl.GoalSettings(stacks=5, couple="all")


def _sweep(goals, calls=None, **fake):
    with mock.patch("srmapp.goals.coupled_on_map", side_effect=fake_coupled(calls=calls, **fake)):
        return run_eval(make_req(), goals=goals, coupled_solve=lambda *a: None)


@pytest.fixture(scope="module")
def swept_all():
    calls = []
    return _sweep(ALL, calls), calls


def _lines(e):
    return [e, *e.sweep]


def test_top_is_1_2_times_the_outer_diameter_without_a_length_limit():
    m = make_8_6()
    assert TOP == pytest.approx(1.2 * m.stator_outer_diameter) and TOP > m.stack_length


def test_stacks_run_evenly_from_the_evaluated_stack_to_the_top(swept_all):
    e, _ = swept_all
    stacks = [x.goals.stack_m for x in _lines(e)]
    np.testing.assert_allclose(stacks, np.linspace(make_8_6().stack_length, TOP, 5), rtol=0, atol=1e-15)
    assert [x.design.machine.stack_length for x in _lines(e)] == stacks
    assert [x.id for x in _lines(e)] == [f"c0-s{k}" for k in range(5)]
    assert {x.goals.cross_section for x in _lines(e)} == {"c0"} and [x.goals.stack_index for x in _lines(e)] == list(range(5))
    assert e.error.startswith("stack sweep 1 of 5") and e.sweep[1].error.startswith("stack sweep 3 of 5")
    # mass grows with the stack
    assert all(a.mass_kg < b.mass_kg for a, b in zip(_lines(e), _lines(e)[1:]))


def test_all_couples_every_feasible_stack(swept_all):
    e, calls = swept_all
    feasible = [x for x in _lines(e) if x.feasible]
    assert feasible and all(x.goals.coupling_from == "own" for x in feasible)
    assert sorted({s for s, _ in calls}) == sorted(x.goals.stack_m for x in feasible)
    assert e.goals.coupling_spread == 0.0      # one factor for every stack here


def test_a_sweep_line_equals_a_separate_restacked_evaluation(swept_all):
    e, _ = swept_all
    one = gl.GoalSettings(stacks=1, couple="all")
    for k in (1, 3):
        x = e.sweep[k - 1]
        with mock.patch("srmapp.goals.coupled_on_map", side_effect=fake_coupled()):
            y = run_eval(make_req(), goals=one, coupled_solve=lambda *a: None, stack_m=x.goals.stack_m)
        assert y.design == x.design and y.winding == x.winding and y.feasible == x.feasible
        for f in ("torque_ratio", "power_ratio", "mass_kg", "peak_power_w", "em_peak_kw_per_kg"):
            assert getattr(y, f) == pytest.approx(getattr(x, f), rel=1e-12, abs=0)
        for f in ("torque", "power", "i_rms"):
            np.testing.assert_allclose(getattr(y.envelope, f), getattr(x.envelope, f), rtol=1e-12, atol=0)
        for f in ("torque_base_nm", "power_top_w", "ripple", "ripple_base", "ripple_top", "coupling_rel_base",
                  "i_ripple_limited_a"):
            assert getattr(y.goals, f) == pytest.approx(getattr(x.goals, f), rel=1e-12, abs=0)


def test_pareto_carries_the_nearest_factor_off_the_front():
    calls = []
    front = [0, 2]
    with mock.patch("srmapp.goals.before_coupling_front", return_value=front):
        e = _sweep(gl.GoalSettings(stacks=5), calls, factor=-0.02)
    lines = _lines(e)
    assert [x.goals.coupling_from for x in lines] == ["own", "s0", "own", "s2", "s2"]
    assert sorted({s for s, _ in calls}) == [lines[0].goals.stack_m, lines[2].goals.stack_m]
    carried = lines[3].goals
    assert carried.coupling_rel_base == -0.02 and carried.coupling_passes is None
    assert "coupling factor carried from stack s2" in lines[3].error
    # the carried ripple is the stack's own uncoupled ripple plus the coupled-minus-uncoupled ripple of s2 (zero here)
    assert carried.ripple == carried.ripple_uncoupled


def test_one_stack_when_the_top_is_the_evaluated_stack():
    with mock.patch("srmapp.evaluate.stack_top", return_value=make_8_6().stack_length):
        e = _sweep(ALL)
    assert e.sweep == () and e.id == "c0-s0" and "stack sweep" not in e.error


def test_before_coupling_front_keeps_the_trade_offs():
    # mass rises with torque along a sweep, so every stack is on the front; a heavier stack with less of
    # everything is not
    from types import SimpleNamespace as NS
    env = lambda t, p: NS(speeds_rpm=np.array([3000.0, 6000.0]), torque=np.array([t, t]), power=np.array([p, p]))  # noqa: E731
    unc = lambda r: {"base": NS(ripple=r), "top": NS(ripple=r)}  # noqa: E731
    evals = [NS(feasible=True, mass_kg=1.0, envelope=env(3.0, 1000.0)),
             NS(feasible=True, mass_kg=1.2, envelope=env(3.5, 1100.0)),
             NS(feasible=True, mass_kg=1.4, envelope=env(3.4, 1050.0)),
             NS(feasible=False, mass_kg=0.5, envelope=env(9.0, 9000.0))]
    assert gl.before_coupling_front(evals, [unc(0.5), unc(0.5), unc(0.6), unc(0.1)], make_req()) == [0, 1]


def test_a_carried_stack_names_a_failed_solve_of_its_source():
    s0 = make_8_6().stack_length
    with mock.patch("srmapp.goals.before_coupling_front", return_value=[0, 2]):
        e = _sweep(gl.GoalSettings(stacks=5), error=ValueError("no convergence"),
                   fails=lambda m: m.stack_length > s0 + 1e-6)
    lines = _lines(e)
    assert lines[0].goals.reason == "" and lines[1].goals.reason == ""
    assert lines[2].goals.reason == "coupled solve failed at base"
    assert [x.goals.reason for x in lines[3:]] == ["coupled solve failed at s2"] * 2
    assert all(not x.feasible for x in lines[2:])


def test_a_carried_stack_names_an_unsettled_source():
    with mock.patch("srmapp.goals.before_coupling_front", return_value=[0, 2]):
        e = _sweep(gl.GoalSettings(stacks=5), unsettled=True)
    assert _lines(e)[3].goals.reason == "coupling unsettled at s2"
