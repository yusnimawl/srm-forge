import dataclasses
import math
from types import SimpleNamespace
from unittest import mock

import pytest

import numpy as np

from srmapp.drive.envelope import Envelope
from srmapp.evaluate import Evaluation
from srmapp.limits import Limit
from srmapp.pipeline import (MAX_SAME_FAILURES, NOT_RATED_NOTE, PEAK_BAND_NOTE, PriorEvaluation, SearchResult,
                            SearchSettings, finalists, margin_sensitive, recommendation, recommended, run_search, search_notes)
from srmapp.requirements import Requirements
from srmapp.thermal import RequirementCheck
from srmapp.sizing.estimates import J_PEAK_SCREEN, J_SCREEN
from srmapp.sizing.generator import sample_candidates
from srmcore.model.design import RegionMaterials


def _req(**kw):
    values = dict(peak_power_w=5_000.0, peak_torque_nm=16.0, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    values.update(kw)
    return Requirements(**values)


def _fake(candidate, req, stage, **kw):
    nan = float("nan")
    if kw["cancel"] is not None and kw["cancel"]():
        return Evaluation(candidate.id, candidate.design, "cancelled", "map cancelled", stage.mass.iron, None,
                          nan, nan, nan, nan, nan, False, None, None)
    return Evaluation(candidate.id, candidate.design, "ok", "", stage.mass.total, None, 1.2, 1.1,
                      5500.0, 5.5 / stage.mass.total, 0.9, True, Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3)), None)


def test_search_runs_stages_in_order_and_respects_shortlist():
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake) as ev:
        res = run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                         SearchSettings(n_candidates=12, shortlist=3, seed=1))
    assert isinstance(res, SearchResult)
    assert res.sampled > 0 and ev.call_count == len(res.evaluations) == 3
    assert not res.cancelled


def test_stage1_rejections_are_counted():
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake):
        res = run_search(_req(peak_torque_nm=5000.0, peak_power_w=1.57e6),
                         SearchSettings(n_candidates=8, shortlist=3, seed=1))
    assert res.stage1_rejected == res.sampled and res.evaluations == ()


def test_cancel_returns_partial_results():
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] > 3   # pre-check, then the fake's own poll for design 1; design 2 is cancelled mid-evaluation
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake):
        res = run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                         SearchSettings(n_candidates=12, shortlist=6, seed=1), cancel=cancel)
    assert res.cancelled
    assert len(res.evaluations) == 1
    assert all(e.status == "ok" for e in res.evaluations)


def test_settings_reach_stage_one():
    seen = []
    real = __import__("srmapp.pipeline", fromlist=["stage1"]).stage1

    def spy(req, p, margin, j_peak, j_peak_max):
        seen.append((margin, j_peak, j_peak_max))
        return real(req, p, margin, j_peak, j_peak_max)
    with mock.patch("srmapp.pipeline.stage1", side_effect=spy), mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake):
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                   SearchSettings(n_candidates=4, shortlist=1, seed=1, j_peak=25e6, j_limit=30e6))
    assert seen and set(seen) == {(SearchSettings().resolved_margin, 25e6, J_PEAK_SCREEN)}


def test_settings_reach_stage_two():
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake) as ev:
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                   SearchSettings(n_candidates=4, shortlist=1, seed=1, j_peak=25e6, j_limit=30e6))
    kw = ev.call_args.kwargs
    assert (kw["j_peak"], kw["j_limit"], kw["j_peak_max"], kw["margin"]) == (25e6, 30e6, J_PEAK_SCREEN, SearchSettings().resolved_margin)


def test_explicit_peak_cap_is_used():
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake) as ev:
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                   SearchSettings(n_candidates=4, shortlist=1, seed=1, j_peak_max=33e6))
    assert ev.call_args.kwargs["j_peak_max"] == 33e6


def test_progress_counts_designs():
    seen = []
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake):
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0), SearchSettings(n_candidates=12, shortlist=3, seed=1),
                   progress=lambda done, total: seen.append((done, total)))
    assert seen[-1] == (3, 3) and [d for d, _ in seen] == [1, 2, 3]


def test_pareto_uses_rated_values():
    cands, _ = sample_candidates(_req(), 4, seed=0)

    def ev(i, feasible, cont, peak):
        c = cands[i]
        return Evaluation(c.id, c.design, "ok", "", 10.0, None, 1.1, 1.1, 1000.0, 3.0, 0.9, feasible, None, None,
                          rated_continuous_kw_per_kg=cont, rated_peak_kw_per_kg=peak)
    nan = float("nan")
    evals = (ev(0, True, 1.0, 3.0), ev(1, True, 2.0, 2.0), ev(2, True, 1.0, 1.0), ev(3, True, nan, nan),
             ev(0, False, 9.0, 9.0))
    res = SearchResult(_req(), 4, {}, 0, evals, False)
    assert {e.id for e in res.pareto()} == {evals[0].id, evals[1].id}


def test_search_is_rated_by_default_and_settings_reach_stage_two():
    assert SearchSettings().j_limit == J_SCREEN and SearchSettings().thermal and SearchSettings().n_speeds == 6
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake) as ev:
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                   SearchSettings(n_candidates=4, shortlist=1, seed=1, thermal=False, n_speeds=3))
    assert (ev.call_args.kwargs["thermal"], ev.call_args.kwargs["n_speeds"]) == (False, 3)


def test_margin_follows_the_worst_material_grade():
    assert SearchSettings().resolved_margin == pytest.approx(1.05)                       # 10JNEX900, grade B
    assert SearchSettings(materials=RegionMaterials()).resolved_margin == pytest.approx(1.12)   # M19, grade C
    mixed = RegionMaterials(stator="10JNEX900", rotor="M19")
    assert SearchSettings(materials=mixed).resolved_margin == pytest.approx(1.12)


def test_explicit_margin_overrides_the_grade_rule():
    assert SearchSettings(margin=1.0).resolved_margin == 1.0


def test_search_candidates_use_the_settings_materials():
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake) as ev:
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                   SearchSettings(n_candidates=4, shortlist=1, seed=1, materials=RegionMaterials(rotor="10JNEX900")))
    assert ev.call_args.args[0].design.machine.materials == RegionMaterials(rotor="10JNEX900")
    assert ev.call_args.kwargs["margin"] == pytest.approx(1.12)


def test_point_progress_reaches_each_stage_two_map():
    seen = []

    def fake(candidate, req, stage, **kw):
        kw["progress"](5, 10)
        return _fake(candidate, req, stage, **kw)
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=fake):
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0), SearchSettings(n_candidates=12, shortlist=2, seed=1),
                   point_progress=lambda *a: seen.append(a))
    assert seen == [(1, 2, 5, 10), (2, 2, 5, 10)]


def test_no_point_progress_passes_none():
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake) as ev:
        run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0), SearchSettings(n_candidates=4, shortlist=1, seed=1))
    assert ev.call_args.kwargs["progress"] is None


def test_candidates_carry_the_rotor_root_fillet():
    from srmapp.sizing.generator import ROTOR_FILLET_SHARE
    from srmcore.post.rotor_stress import pole_half_width
    cands, _ = sample_candidates(_req(), 4, seed=0)
    for c in cands:
        m = c.design.machine
        root = 2 * pole_half_width(m, m.rotor_yoke_outer_radius)
        assert m.rotor_fillet_radius == pytest.approx(ROTOR_FILLET_SHARE * root)


def _failing(statuses):
    it = iter(statuses)

    def fake(candidate, req, stage, **kw):
        status = next(it)
        if status == "ok":
            return _fake(candidate, req, stage, **kw)
        return Evaluation(candidate.id, candidate.design, status, f"{status} last", stage.mass.iron, None,
                          *([float("nan")] * 5), False, None, None)
    return fake


def _run(statuses):
    with mock.patch("srmapp.pipeline.evaluate_stage2", _failing(statuses)):
        return run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                          SearchSettings(n_candidates=60, shortlist=len(statuses), seed=1))


def test_third_failure_of_one_status_stops_the_search():
    res = _run(["ok", "MapFailed", "MapFailed", "ok", "MapFailed", "ok", "ok"])
    assert len(res.evaluations) == 5 and not res.cancelled
    assert res.stopped == "stopped after 3 evaluations failed with MapFailed: MapFailed last"


def test_two_failures_of_each_of_two_statuses_do_not_stop_it():
    res = _run(["MapFailed", "ValueError", "MapFailed", "ValueError", "ok"])
    assert len(res.evaluations) == 5 and res.stopped == ""


def test_no_winding_results_do_not_stop_the_search():
    res = _run(["no_winding"] * 3 + ["ok"])
    assert len(res.evaluations) == 4 and res.stopped == ""


def test_progress_is_called_for_the_evaluation_that_stops_the_search():
    seen = []
    with mock.patch("srmapp.pipeline.evaluate_stage2", _failing(["MapFailed"] * 3 + ["ok"])):
        res = run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                         SearchSettings(n_candidates=60, shortlist=4, seed=1), progress=lambda d, t: seen.append(d))
    assert res.stopped and seen == [1, 2, 3]


def _evs(*rows):
    """rows: (feasible, mass, rated continuous, nominal check holds or None)"""
    cands, _ = sample_candidates(_req(), 6, seed=0)
    out = []
    for c, (feasible, mass, cont, nom) in zip(cands, rows):
        check = None if nom is None else RequirementCheck(nom, None, (), (), ())
        out.append(Evaluation(c.id, c.design, "ok", "", mass, None, 1.1, 1.1, 1000.0, 3.0, 0.9, feasible, None, None,
                              rated_continuous_kw_per_kg=cont, rated_peak_kw_per_kg=cont, nominal_check=check))
    return SearchResult(_req(), 6, {}, 0, tuple(out), False)


def test_recommended_is_lightest_first_with_ties_by_rated_continuous():
    res = _evs((True, 3.0, 1.0, None), (True, 2.0, 1.0, None), (True, 2.0, 2.0, None), (False, 1.0, 5.0, None),
               (True, 0.5, float("nan"), None))
    assert [(e.mass_kg, e.rated_continuous_kw_per_kg) for e in res.recommended()] == [(2.0, 2.0), (2.0, 1.0), (3.0, 1.0)]
    assert res.recommendation is res.recommended()[0] and res.notes == (PEAK_BAND_NOTE,)


def test_lighter_design_holding_the_nominal_check_withholds_the_recommendation():
    res = _evs((True, 2.0, 1.0, None), (False, 1.0, float("nan"), True))
    assert res.recommendation is None and res.margin_sensitive() == (res.evaluations[1],)
    assert res.recommended() == (res.evaluations[0],)


def test_lighter_design_failing_the_nominal_check_leaves_the_recommendation():
    res = _evs((True, 2.0, 1.0, None), (False, 1.0, float("nan"), False), (False, 0.5, float("nan"), None))
    assert res.recommendation is res.evaluations[0] and res.margin_sensitive() == ()


def test_lighter_design_failing_a_hard_limit_is_not_margin_sensitive():
    res = _evs((True, 2.0, 1.0, None), (False, 1.0, float("nan"), True))
    lim = Limit("bearing_speed", "fail", 2.0, 1.0, "over the limit")
    res = dataclasses.replace(res, evaluations=(res.evaluations[0], dataclasses.replace(res.evaluations[1], limits=(lim,))))
    assert res.margin_sensitive() == () and res.recommendation is res.evaluations[0]


def test_thermal_off_search_recommends_nothing():
    res = _evs((True, 2.0, float("nan"), None))
    assert res.recommended() == () and res.recommendation is None and res.notes == (NOT_RATED_NOTE,)


def _search(fake=_fake, shortlist=3, **kw):
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=fake) as ev:
        res = run_search(_req(peak_torque_nm=2.0, peak_power_w=630.0),
                         SearchSettings(n_candidates=60, shortlist=shortlist, seed=1, **kw.pop("settings", {})), **kw)
    return res, ev


def test_on_evaluation_gets_each_new_evaluation():
    seen = []
    res, _ = _search(on_evaluation=lambda e, s: seen.append((e, s)))
    assert [e.id for e, _ in seen] == [e.id for e in res.evaluations] and len(seen) == 3
    assert all(s >= 0 for _, s in seen)


def test_done_designs_are_skipped_and_counted():
    full, _ = _search()
    ids = [e.id for e in full.evaluations]
    seen = []
    res, ev = _search(done={ids[0]: PriorEvaluation("ok", True)}, on_evaluation=lambda e, s: seen.append(e.id))
    assert [c.args[0].id for c in ev.call_args_list] == ids[1:]
    assert [e.id for e in res.evaluations] == ids[1:] and seen == ids[1:]


def test_run_search_calls_on_candidate():
    full, _ = _search()
    ids = [e.id for e in full.evaluations]
    seen = []
    _, ev = _search(done={ids[0]: PriorEvaluation("ok", True)}, on_candidate=seen.append)
    called = [c.args[0] for c in ev.call_args_list]
    assert seen == [c.design for c in called] and len(seen) == 2


def test_done_failures_count_toward_the_stop():
    fail = lambda n: _failing(["RuntimeError"] * n)   # noqa: E731
    full, _ = _search(fail(3))
    ids = [e.id for e in full.evaluations]
    done = {i: PriorEvaluation("RuntimeError", False, "boom") for i in ids[:2]}
    res, _ = _search(fail(1), done=done)
    assert len(res.evaluations) == 1
    assert res.stopped.startswith(f"stopped after {MAX_SAME_FAILURES}")


def test_done_feasible_counts_toward_per_pole_set_cap():
    full, _ = _search(shortlist=6, settings=dict(per_pole_set=1))
    ids = [e.id for e in full.evaluations]
    res, _ = _search(shortlist=6, settings=dict(per_pole_set=1), done={ids[0]: PriorEvaluation("ok", True)})
    assert [e.id for e in res.evaluations] == ids[1:]


def test_rule_functions_equal_search_result():
    for rows in [((True, 3.0, 1.0, None), (True, 2.0, 2.0, None), (False, 1.0, 5.0, None)),
                 ((True, 2.0, 1.0, None), (False, 1.0, float("nan"), True)),
                 ((True, 2.0, 1.0, None), (False, 1.0, float("nan"), False)),
                 ((True, 2.0, float("nan"), None),), ()]:
        res = _evs(*rows)
        ev = res.evaluations
        assert recommended(ev) == res.recommended() and margin_sensitive(ev) == res.margin_sensitive()
        assert recommendation(ev) is res.recommendation and search_notes(ev) == res.notes


def test_loss_only_reaches_evaluate_stage2():
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=_fake) as ev:
        run_search(_req(), SearchSettings(thermal=False, loss_only=True, shortlist=2, n_candidates=12, seed=1),
                   solver="skfem")
    assert ev.call_args_list
    assert all(c.kwargs["loss_only"] is True and c.kwargs["thermal"] is False for c in ev.call_args_list)


def test_loss_only_with_thermal_is_refused():
    with pytest.raises(ValueError):
        SearchSettings(loss_only=True)


def test_finalists_order_and_cut():
    nan = float("nan")
    items = [SimpleNamespace(em_peak_kw_per_kg=p, continuous_loss_w_per_kg=l, mass_kg=m, feasible=f)
             for p, l, m, f in [(5, 10, 3, True), (6, 20, 4, True), (6, 10, 5, True), (9, 1, 1, False),
                                (nan, 1, 1, True), (6, nan, 2, True)]]
    got = finalists(items, 3)
    assert [(e.em_peak_kw_per_kg, e.continuous_loss_w_per_kg, e.mass_kg) for e in got][:2] == [(6, 10, 5), (6, 20, 4)]
    assert got[2] is items[5]
    assert len(finalists(items, 10)) == 4


def test_stack_target():
    from srmapp.cooling import TORQUE_FLOOR
    from srmapp.stack import RATED_ALLOWANCE
    assert SearchSettings().stack_target is None
    s = SearchSettings(stack_solve=True)
    assert s.stack_target == pytest.approx(max(s.resolved_margin, 1 + TORQUE_FLOOR) * (1 + RATED_ALLOWANCE))
    with pytest.raises(ValueError):
        SearchSettings(rated_allowance=-0.1)


def test_run_search_passes_the_stack_target():
    _, ev = _search(settings=dict(stack_solve=True))
    assert ev.call_args_list and all(
        c.kwargs["stack_target"] == pytest.approx(SearchSettings(stack_solve=True).stack_target) for c in ev.call_args_list)
    _, ev = _search()
    assert all(c.kwargs["stack_target"] is None for c in ev.call_args_list)


def test_stack_mode_checks_limits_at_the_lower_stack():
    from srmapp.limits import hard_limits as real
    seen = {}

    def bending_fails_when_long(req, machine):
        top = seen.setdefault("top", {})
        long_ = machine.stack_length > 0.6 * 1.2 * machine.stator_outer_diameter
        top[long_] = top.get(long_, 0) + 1
        out = [lim for lim in real(req, machine) if lim.name != "bending"]
        return out + [Limit("bending", "fail" if long_ else "pass", 1.0, 1.0, "", "")]

    with mock.patch("srmapp.pipeline.hard_limits", bending_fails_when_long):
        res, _ = _search(settings=dict(stack_solve=True))
        normal, _ = _search()
    assert "bending" not in res.limit_rejected and res.evaluations
    assert normal.limit_rejected.get("bending", 0) > 0
