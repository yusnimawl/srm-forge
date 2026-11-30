import pytest
from conftest import make_8_6
from test_app_evaluate import _req

from srmapp.sizing.stage1 import BOUND_SHARE, stage1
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
