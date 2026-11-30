import dataclasses
import functools
from unittest import mock

import numpy as np
import pytest
from conftest import make_8_6
from test_app_evaluate import _cand, _map, _req

from srmcore.maps.end_winding import end_winding_inductance, with_end_winding

from srmapp.evaluate import evaluate_stage2
from srmapp.sizing.estimates import active_mass
from srmapp.sizing.stage1 import BOUND_SHARE, stage1
from srmapp.turns import END_IMAGE_FACTOR, ScanCancelled, TurnsChoice, choose_turns, restack
from srmapp.stack import MAX_STACK_SCANS, STACK_TOL_REL, at_stack, lower_stack, solve_stack, stack_estimate


def law(s):       # the probe's shape: 1.151 at 162.5 mm, exponent 0.82
    return 1.151 * (s / 0.1625) ** 0.82

ROOT = 0.1625 * (1.232 / 1.151) ** (1 / 0.82)


def test_power_law_converges_in_few_scans():
    r = solve_stack(law, 0.05, 0.2, 1.232)
    assert r.reached and ROOT <= r.stack_m <= ROOT / (1 - STACK_TOL_REL)
    assert law(r.stack_m) >= 1.232 and len(r.scans) <= 4 and r.scans[0][0] == 0.2


def test_target_missed_at_the_top_keeps_the_top():
    r = solve_stack(lambda s: 1.07, 0.05, 0.2, 1.232)
    assert (r.reached, r.stack_m, len(r.scans)) == (False, 0.2, 1) and "not reached" in r.note


def test_feasible_at_the_bottom_returns_the_bottom():
    r = solve_stack(lambda s: 5.0, 0.05, 0.2, 1.232)
    assert r.reached and r.stack_m == 0.05 and len(r.scans) == 2


def test_bottom_at_top_scans_once():
    r = solve_stack(law, 0.2, 0.2, 1.232)
    assert r.reached and r.stack_m == 0.2 and len(r.scans) == 1


def test_step_never_returns_a_missing_stack():
    step = lambda s: 2.0 if s >= 0.15 else 0.5
    r = solve_stack(step, 0.05, 0.2, 1.232)
    assert r.reached and 0.15 <= r.stack_m <= 0.2 and len(r.scans) <= MAX_STACK_SCANS
    assert all(w >= 1.232 for s, w in r.scans if s == r.stack_m)


def test_each_stack_scanned_once():
    seen = []
    solve_stack(lambda s: seen.append(s) or law(s), 0.05, 0.2, 1.232)
    assert len(seen) == len(set(seen))


def test_bounds_and_estimate():
    m, req = make_8_6(), _req()
    stage = stage1(req, m)
    lo = lower_stack(m, stage, req, 1.232)
    assert lo == pytest.approx(min(m.stack_length, m.stack_length * 1.232 * req.peak_torque_nm / stage.torque_upper))
    est = stack_estimate(m, stage, req, 1.232)
    assert lo <= est <= m.stack_length
    assert est == pytest.approx(min(m.stack_length, max(lo, lo / BOUND_SHARE)))
    assert at_stack(m, 0.05).model_dump(exclude={"stack_length"}) == m.model_dump(exclude={"stack_length"})


@pytest.mark.parametrize("low", [0.0, -1.0, float("nan")])
def test_unusable_miss_takes_the_midpoint(low):
    step = lambda s: 2.0 if s >= 0.15 else low
    r = solve_stack(step, 0.05, 0.2, 1.232)
    assert r.reached and 0.15 <= r.stack_m <= 0.2 and len(r.scans) <= MAX_STACK_SCANS
    assert step(r.stack_m) >= 1.232


def test_nan_at_the_top_is_a_miss():
    r = solve_stack(lambda s: float("nan"), 0.05, 0.2, 1.232)
    assert (r.reached, r.stack_m, len(r.scans)) == (False, 0.2, 1)


def test_scan_limit_stops_with_a_meeting_stack():
    step = lambda s: 2.0 if s >= 0.15 else 0.5
    r = solve_stack(step, 0.05, 0.2, 1.232, max_scans=3)
    assert len(r.scans) == 3 and r.reached and step(r.stack_m) >= 1.232


HI = make_8_6().stack_length


def _run_stack(slope, cancel_on_call=None, **kw):
    """evaluate_stage2 on a synthetic map; every scan point's worst ratio is slope * stack / HI."""
    req = _req()
    stage = stage1(req, make_8_6())
    calls = []

    def choose(result, machine, *a, **k):
        if cancel_on_call is not None and len(calls) + 1 == cancel_on_call:
            raise ScanCancelled()
        calls.append((machine.stack_length, result))
        c = choose_turns(result, machine, *a, **k)
        w = slope * machine.stack_length / HI
        scan = tuple(dataclasses.replace(p, torque_ratio=w, power_ratio=w, feasible=w >= k["margin"]) for p in c.scan)
        ranked = tuple(p for p in scan if p.feasible)
        return TurnsChoice(scan[0], bool(ranked), c.envelope, scan, c.capped, ranked)

    with mock.patch("srmapp.evaluate.build_map", return_value=_map(stage)), mock.patch("srmapp.evaluate.choose_turns", choose):
        e = evaluate_stage2(_cand(), req, stage, max_turns=4, thermal=False, **kw)
    return e, calls, stage


@functools.cache
def _solved():
    return _run_stack(2.0, stack_target=1.232)


def test_stack_solve_moves_the_design_to_the_solved_stack(monkeypatch):
    e, calls, stage = _solved()
    s_star = HI * 1.232 / 2.0
    assert lower_stack(make_8_6(), stage, _req(), 1.232) < s_star
    assert s_star <= e.design.machine.stack_length <= s_star / (1 - STACK_TOL_REL)
    assert e.mass_kg == pytest.approx(active_mass(e.design.machine).iron + e.winding.copper_mass)
    assert e.error.startswith("stack solved:") and e.feasible
    assert e.id == _cand().id


def test_stack_solve_reuses_the_last_scan(monkeypatch):
    e, calls, _ = _solved()
    assert len(calls) == len({s for s, _ in calls}) and calls[0][0] == HI
    assert e.design.machine.stack_length in {s for s, _ in calls}


def test_stack_solve_restacks_the_map(monkeypatch):
    e, calls, stage = _solved()
    s, r = calls[-1]
    np.testing.assert_allclose(r.torque_arkkio, _map(stage).torque_arkkio * s / HI, rtol=1e-12)
    m_s = at_stack(make_8_6(), s)
    want = with_end_winding(restack(_map(stage), make_8_6(), m_s), end_winding_inductance(m_s, image_factor=END_IMAGE_FACTOR))
    np.testing.assert_allclose(r.psi, want.psi, rtol=1e-12)


def test_target_missed_stays_at_the_top(monkeypatch):
    e, calls, _ = _run_stack(1.07, stack_target=1.232)
    assert len(calls) == 1 and e.design.machine.stack_length == HI
    assert e.feasible and "not reached" in e.error


def test_cancel_inside_the_stack_solve(monkeypatch):
    e, _, _ = _run_stack(2.0, stack_target=1.232, cancel_on_call=2)
    assert e.status == "cancelled"


def test_no_stack_target_is_unchanged(monkeypatch):
    e, calls, _ = _run_stack(2.0)
    assert [s for s, _ in calls] == [HI] and e.design.machine.stack_length == HI
    assert not e.error.startswith("stack")


def test_infinite_worst_after_the_top_does_not_raise():
    calls = []
    def f(s):
        calls.append(s)
        return 1.3 if len(calls) == 1 else float("inf")
    r = solve_stack(f, 0.05, 0.2, 1.232)
    assert r.reached and 0.05 <= r.stack_m <= 0.2
