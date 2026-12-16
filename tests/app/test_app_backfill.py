"""Backfill of the stage-2 goal fields into old study lines (srmapp.study.backfill) and the cache-only map."""
import sys
import tempfile
from unittest import mock

import numpy as np
import pytest

from map_fixtures import synthetic_map
from srmapp.cooling import CoolingSetup
from srmapp.drive.envelope import Envelope
from srmapp.evaluate import MAP_MISSING, Evaluation, cached_raw_map, evaluate_stage2
from srmapp.goals import Goals, GoalSettings
from srmapp.references import make_8_6
from srmapp.requirements import Requirements
from srmapp.sizing.generator import Candidate
from srmapp.sizing.stage1 import stage1
from srmapp.sizing.winding import DENSITY_MAX_TURNS, density_windings
import json

from srmapp.study import OUTPUT, StudySpec, backfill, needs_backfill, read_lines, run_all
from srmcore.maps import build_map
from srmcore.model.design import Design, MeshSettings

STUDY = StudySpec(name="t", requirements=dict(peak_power_w=630.0), speed=dict(wheel_rpm=9000.0, base_share=1 / 3, ratios=(1.0,)),
                  coolings={"jacket": CoolingSetup(), "spray": CoolingSetup()}, seeds=(1,),
                  settings=dict(n_candidates=12, shortlist=3), finalists=2)
ENV = Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3))


def _winding(candidate, req, stage, kw):
    cap = stage.j_peak_max if kw["j_peak_max"] is None else kw["j_peak_max"]
    return density_windings(candidate.design.machine, req, kw["j_peak"], DENSITY_MAX_TURNS, cap)[1]


@pytest.fixture
def old_study(tmp_path):
    """A rated study folder written before the goal fields existed: design lines with a winding."""
    def stage2(candidate, req, stage, **kw):
        assert kw["goals"] is None
        return Evaluation(candidate.id, candidate.design, "ok", "", stage.mass.total, _winding(candidate, req, stage, kw),
                          1.2, 1.1, 5500.0, 5.5 / stage.mass.total, 0.9, True, ENV, None,
                          em_peak_kw_per_kg=5.5 / stage.mass.total)

    def rate(inputs, *, case_id, **kw):
        return Evaluation(case_id, inputs.design, "ok", "", 5.0, None, 1.2, 1.1, 5500.0, 1.0, 0.9, True, None, None)

    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=stage2), \
            mock.patch("srmapp.study.evaluate_design", side_effect=rate), \
            mock.patch("srmapp.study.disk_low", lambda c: None):
        assert run_all(STUDY, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)
    return tmp_path


def _fake_stage2(missing=(), calls=None):
    def stage2(candidate, req, stage, **kw):
        if calls is not None:
            calls.append((candidate.id, kw["stack_m"], kw["only"].turns))
        assert kw["map_cached_only"] is True and kw["thermal"] is False
        assert kw["goals"] == GoalSettings(stacks=1, couple="all")
        if candidate.id in missing:
            return Evaluation(candidate.id, candidate.design, MAP_MISSING, "map not in the cache", 1.0, None,
                              *([np.nan] * 5), False, None, None)
        g = Goals(candidate.id, 0, kw["stack_m"], torque_base_nm=0.2, power_top_w=640.0, ripple=0.35,
                  ripple_base=0.35, ripple_top=0.3, coupling_rel_base=-0.02, coupling_from="own", meets=True)
        return Evaluation(f"{candidate.id}-s0", candidate.design, "ok", "", 1.0, kw["only"], 1.2, 1.1, 5500.0, 1.0,
                          0.9, True, ENV, None, goals=g)
    return stage2


def test_backfill_fills_lines_and_shares_coolings(old_study):
    before = read_lines(old_study / OUTPUT)
    designs = [d for d in before if d["kind"] == "design"]
    assert designs and all(needs_backfill(d) for d in designs)
    missing_id = designs[0]["id"]
    calls = []
    with mock.patch("srmapp.study.evaluate_stage2", side_effect=_fake_stage2({missing_id}, calls)):
        got = backfill(STUDY, old_study, cache_dir=old_study / "c", workers=1, stop=lambda: False)
    after = read_lines(old_study / OUTPUT)
    assert len(after) == len(before) and [d["kind"] for d in after] == [d["kind"] for d in before]
    filled = [d for d in after if d.get("backfilled")]
    n_jacket = len([d for d in designs if d["cooling"] == "jacket"])
    assert got.filled == len(filled) == 2 * (n_jacket - 1)    # the spray lines share the jacket computation
    assert got.missing == 2                                    # one design id, both coolings
    assert len(calls) == n_jacket                             # one computation per design
    for d in filled:
        old = next(b for b in before if (b.get("id"), b["cooling"], b["kind"]) == (d["id"], d["cooling"], d["kind"]))
        assert d["feasible"] == old["feasible"] and d["torque_base_nm"] == 0.2 and d["ripple"] == 0.35
        assert d["coupled_meets"] is True and d["cross_section"] == d["id"] and d["stack_index"] == 0
        assert d["binding"]
    untouched = [d for d in after if d.get("id") == missing_id]
    assert all(d.get("ripple") is None and not d.get("backfilled") for d in untouched)
    rated = [d for d in after if d["kind"] == "rated"]
    assert rated and got.skipped == len(rated)                 # the fake ratings carry no winding


def test_backfill_stop_keeps_the_file_whole(old_study):
    before = read_lines(old_study / OUTPUT)
    n = []

    def stop():
        return len(n) >= 1

    with mock.patch("srmapp.study.evaluate_stage2", side_effect=_fake_stage2()):
        got = backfill(STUDY, old_study, cache_dir=old_study / "c", workers=1, stop=stop,
                       progress=lambda i, t: n.append(i))
    after = read_lines(old_study / OUTPUT)
    assert len(after) == len(before) and got.filled == 1 and sum(bool(d.get("backfilled")) for d in after) == 1
    with mock.patch("srmapp.study.evaluate_stage2", side_effect=_fake_stage2()):
        again = backfill(STUDY, old_study, cache_dir=old_study / "c", workers=1, stop=lambda: False)
    assert again.filled == sum(1 for d in before if d["kind"] == "design") - 1


def _design():
    return Design(machine=make_8_6(), mesh=MeshSettings(preset="screening"))


def test_cached_raw_map_mirrors_build_map(tmp_path):
    def fake(static, design, angles, currents, **kw):
        return synthetic_map(n_angles=len(angles), currents=currents, la_node=False)

    d = _design()
    with mock.patch("srmcore.maps.api.run_map", side_effect=fake), \
            mock.patch("srmcore.maps.api.build_machine_mesh", lambda d: None):
        r = build_map(d, 20.0, cache_dir=tmp_path, workers=1)
    hit = cached_raw_map(d, 20.0, cache_dir=tmp_path)
    assert hit is not None and np.array_equal(hit.psi, r.psi)
    assert cached_raw_map(d, 21.0, cache_dir=tmp_path) is None and cached_raw_map(d, 20.0) is None


def test_map_cached_only_gives_map_missing_without_a_solve(tmp_path):
    req = Requirements(peak_power_w=630.0, peak_torque_nm=2.0, base_speed_rpm=3000.0, max_speed_rpm=9000.0)
    c = Candidate("c0", _design())
    with mock.patch("srmapp.evaluate.build_map", side_effect=AssertionError("no solve")):
        ev = evaluate_stage2(c, req, stage1(req, c.design.machine), thermal=False, cache_dir=tmp_path,
                             map_cached_only=True)
    assert ev.status == MAP_MISSING and not ev.feasible


def test_backfill_skips_a_line_whose_stored_design_is_not_the_resampled_one(old_study):
    path = old_study / OUTPUT
    lines = read_lines(path)
    target = next(d for d in lines if d["kind"] == "design")
    for d in lines:   # the same id in every cooling: the line no longer describes the candidate sampled again
        if d.get("id") == target["id"]:
            d["design"]["machine"]["stator_outer_diameter"] *= 1.01
    path.write_text("".join(json.dumps(d) + "\n" for d in lines))
    calls = []
    with mock.patch("srmapp.study.evaluate_stage2", side_effect=_fake_stage2(calls=calls)):
        got = backfill(STUDY, old_study, cache_dir=old_study / "c", workers=1, stop=lambda: False)
    after = read_lines(path)
    mine = [d for d in after if d.get("id") == target["id"]]
    assert mine and all(d.get("ripple") is None and not d.get("backfilled") for d in mine)
    assert target["id"] not in [c for c, _, _ in calls]
    n_mine = sum(1 for d in mine if d["kind"] == "design")
    assert got.reasons.get("design differs") == n_mine and got.skipped >= n_mine
    assert sum(got.reasons.values()) == got.skipped


@pytest.mark.parametrize("version, cap", [("0.24.0", False), (None, False), ("0.25.0", True)])
def test_backfill_samples_lines_as_their_srmapp_version_did(old_study, version, cap):
    # srmapp before 0.25.0 did not cut stack-solve candidates to the bending limit, so their ids only come back
    # without the cut
    from srmapp import study as st
    path = old_study / OUTPUT
    lines = read_lines(path)
    for d in lines:
        if d["kind"] == "design":
            d.pop("srmapp_version", None)
            if version is not None:
                d["srmapp_version"] = version
    path.write_text("".join(json.dumps(d) + "\n" for d in lines))
    with mock.patch("srmapp.study.search_candidates", wraps=st.search_candidates) as sc, \
            mock.patch("srmapp.study.evaluate_stage2", side_effect=_fake_stage2()):
        got = backfill(STUDY, old_study, cache_dir=old_study / "c", workers=1, stop=lambda: False)
    assert sc.call_count == 1 and sc.call_args.kwargs["bending_cap"] is cap
    assert got.filled > 0


def test_version_tuple_orders_versions():
    from srmapp.study import _version_tuple
    assert _version_tuple("0.24.0") < (0, 25, 0) <= _version_tuple("0.25.0") < _version_tuple("0.25.1")
    assert _version_tuple(None) == () < (0, 25, 0) and _version_tuple("x") == ()
