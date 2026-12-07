import hashlib
import math
from pathlib import Path
from unittest import mock

import numpy as np
import pytest
from pydantic import ValidationError

import srmcore
from srmapp import __version__ as SRMAPP_VERSION
from srmapp.bike_search import BikeSpec
from srmapp.cooling import CoolingSetup
from srmapp.drive.envelope import Envelope
from srmapp.evaluate import Evaluation
from srmapp.requirements import Requirements
from srmapp.pipeline import SearchSettings
from srmapp.study import (OUTPUT, RunHashMismatch, StudyLocked, StudySpec, check_cache_dir, check_run_hashes,
                          lock_folder, read_lines, requirements_for, run_all, run_hash, run_keys, settings_for)

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
REQ = dict(peak_power_w=30_000.0, bus_voltage_v=300.0, max_bus_voltage_v=420.0, max_outer_diameter_m=0.200,
           max_length_m=0.18, phase_current_a=170.0, switching_frequency_hz=20_000.0, continuous_power_w=12_000.0)
BIKE = dict(loss_only=True, wheel_rpm=1326.0, base_share=1 / 3, requirements=REQ, ratios=(8, 15),
            coolings={"jacket": CoolingSetup()}, seeds=(0, 1), settings=dict(shortlist=10, preset="screening"))
SWEEP = BikeSpec(**BIKE).to_study("x").model_dump()
STUDY = StudySpec(name="t", requirements=dict(peak_power_w=630.0), speed=dict(wheel_rpm=9000.0, base_share=1 / 3, ratios=(1.0,)),
                  coolings={"jacket": CoolingSetup()}, seeds=(1,), settings=dict(n_candidates=12, shortlist=3), finalists=2)


def old_hash(bike: BikeSpec, ratio, cooling, seed):
    # the pre-move formula, written out so the check survives version bumps
    top = bike.wheel_rpm * ratio
    base = top * bike.base_share
    req = Requirements(**{**bike.requirements, "peak_torque_nm": bike.requirements["peak_power_w"] / (base * 2 * math.pi / 60),
                          "base_speed_rpm": base, "max_speed_rpm": top, "cooling": bike.coolings[cooling]})
    st = SearchSettings(**{**bike.settings, "thermal": False, "loss_only": True, "seed": seed})
    h = hashlib.sha256()
    for part in (req.model_dump_json(), repr(st), SRMAPP_VERSION, srmcore.__version__):
        h.update(part.encode())
        h.update(b"\0")
    return h.hexdigest()


@pytest.mark.parametrize("name", ["bike_search.json", "bike_search_smoke.json"])
def test_bike_example_keeps_run_hashes(name):
    bike = BikeSpec.model_validate_json((EXAMPLES / name).read_text())
    study = bike.to_study("x")
    assert [tuple(k) for k in run_keys(study)] == [(r, c, s) for r in bike.ratios for s in bike.seeds for c in bike.coolings]
    for k in run_keys(study):
        assert run_hash(requirements_for(study, k.ratio, k.cooling), settings_for(study, k.seed)) == old_hash(bike, *k)


def test_study_spec_refusals():
    with pytest.raises(ValidationError, match="requirements"):   # derived key with a ratio sweep
        StudySpec(**{**SWEEP, "requirements": {**REQ, "max_speed_rpm": 1.0}})
    with pytest.raises(ValidationError):                        # one speed without base and top
        StudySpec(**{**SWEEP, "speed": None})
    with pytest.raises(ValidationError, match="settings"):
        StudySpec(**{**SWEEP, "settings": {"seed": 3}})
    with pytest.raises(ValueError, match="loss-only"):
        BikeSpec(**{**BIKE, "loss_only": False}).to_study("x")


def test_one_speed_study_has_ratio_one():
    s = StudySpec(**{**SWEEP, "speed": None, "requirements": {**REQ, "base_speed_rpm": 3000.0, "max_speed_rpm": 9000.0}})
    assert {k.ratio for k in run_keys(s)} == {1.0}
    assert requirements_for(s, 1.0, "jacket").peak_torque_nm == pytest.approx(30_000 / (3000 * 2 * math.pi / 60))


def test_settings_for_takes_materials_and_pole_sets():
    s = StudySpec(**{**SWEEP, "settings": {"pole_sets": [[8, 6, 4]], "materials": {"stator": "10JNEX900", "rotor": "10JNEX900"}}})
    got = settings_for(s, 3)
    assert got.pole_sets == ((8, 6, 4),) and got.materials.stator == "10JNEX900"
    assert got.thermal is False and got.loss_only is True and got.seed == 3


@pytest.fixture
def fake_search():
    def stage2(candidate, req, stage, **kw):
        kw["progress"](1, 4)
        env = Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3))
        return Evaluation(candidate.id, candidate.design, "ok", "", stage.mass.total, None, 1.2, 1.1, 5500.0,
                          5.5 / stage.mass.total, 0.9, True, env, None, em_peak_kw_per_kg=5.5 / stage.mass.total)

    def rate(inputs, *, case_id, **kw):
        kw["progress"] and kw["progress"](1, 2)
        return Evaluation(case_id, inputs.design, "ok", "", 5.0, None, 1.2, 1.1, 5500.0, 1.0, 0.9, True, None, None)

    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=stage2), \
            mock.patch("srmapp.study.evaluate_design", side_effect=rate), \
            mock.patch("srmapp.study.disk_low", lambda c: None):
        yield


def test_run_all_reports_lines_and_current(tmp_path, fake_search):
    lines, current, points = [], [], []
    assert run_all(STUDY, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False,
                   on_line=lines.append,
                   on_current=lambda d, i, n: (current.append(d), points.append((i, n)) if d and n == 4 else None))
    assert [d["kind"] for d in lines] == [d["kind"] for d in read_lines(tmp_path / OUTPUT)]
    assert any(d is not None for d in current) and current[-1] is None
    assert points and all(i == 1 and n == 4 for i, n in points)


def test_run_all_raises_run_hash_mismatch(tmp_path, fake_search):
    run_all(STUDY, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)
    assert check_run_hashes(STUDY, tmp_path) is None
    other = STUDY.model_copy(update={"settings": {**STUDY.settings, "shortlist": 99}})
    assert check_run_hashes(other, tmp_path) is not None
    with pytest.raises(RunHashMismatch, match="another run_hash"):
        run_all(other, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)


def test_lock_folder_refuses_second_holder(tmp_path):
    with lock_folder(tmp_path):
        with pytest.raises(StudyLocked):
            with lock_folder(tmp_path):
                pass


def test_check_cache_dir_refuses_volatile(tmp_path, monkeypatch):
    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path)
    with pytest.raises(ValueError, match="persistent"):
        check_cache_dir(tmp_path / "c")


STACK = STUDY.model_copy(update={"settings": dict(n_candidates=12, shortlist=3, stack_solve=True)})
REQ_8 = requirements_for(STACK, 1.0, "jacket")


def test_default_margin_keeps_hash_and_target():
    a = settings_for(STACK, 0)
    b = settings_for(STACK.model_copy(update={"margin": 1.232}), 0)
    assert a.stack_target_override is None and b.stack_target_override is None
    assert run_hash(REQ_8, a) == run_hash(REQ_8, b)
    assert a.stack_target == pytest.approx(1.232)


def test_margin_moves_stack_target_not_feasibility():
    s = settings_for(STACK.model_copy(update={"margin": 1.15}), 0)
    assert s.stack_target == 1.15
    assert s.resolved_margin == pytest.approx(1.05)
    assert run_hash(REQ_8, s) != run_hash(REQ_8, settings_for(STACK, 0))


def test_override_is_ignored_without_stack_solve():
    assert SearchSettings(stack_target_override=1.2).stack_target is None


def test_margin_needs_stack_solve():
    with pytest.raises(ValidationError, match="margin") as exc:
        StudySpec(**{**SWEEP, "margin": 1.2, "settings": {"preset": "screening"}})
    assert exc.value.errors()[0]["loc"] == ("margin",)


def test_margin_below_feasibility_is_refused():
    with pytest.raises(ValidationError, match="1.050") as exc:
        StudySpec(**{**SWEEP, "margin": 1.02, "settings": {"preset": "screening", "stack_solve": True}})
    assert exc.value.errors()[0]["loc"] == ("margin",)


@pytest.mark.parametrize("bad", [dict(materials={"stator": "nope", "rotor": "nope"}), dict(materials=[1]),
                                 dict(pole_sets=5), dict(pole_sets=[[8, 6]])])
@pytest.mark.parametrize("margin", [None, 1.2])
def test_bad_materials_and_pole_sets_are_validation_errors(bad, margin):
    with pytest.raises(ValidationError):
        StudySpec(**{**SWEEP, "margin": margin, "settings": {"stack_solve": True, **bad}})
