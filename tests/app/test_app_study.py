import dataclasses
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
from srmapp.references import make_8_6
from srmcore.model.design import Design
from srmcore.mesh.settings import MeshSettings
from srmapp.sizing.estimates import active_length
from srmapp.thermal import HOT_SPOT_ABOVE, NO_STROKE
from srmapp.study import (OUTPUT, RunKey, binding, design_line, RunHashMismatch, StudyLocked, StudySpec, check_cache_dir, check_run_hashes,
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


@pytest.mark.parametrize("req", [{k: v for k, v in REQ.items() if k != "peak_power_w"}, {**REQ, "peak_power_w": 0}])
def test_study_spec_needs_positive_peak_power(req):
    with pytest.raises(ValidationError, match="peak_power_w"):
        StudySpec(**{**SWEEP, "requirements": req})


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
                                 dict(pole_sets=5), dict(pole_sets=[[8, 6]]), dict(pole_sets=[])])
@pytest.mark.parametrize("margin", [None, 1.2])
def test_bad_materials_and_pole_sets_are_validation_errors(bad, margin):
    with pytest.raises(ValidationError):
        StudySpec(**{**SWEEP, "margin": margin, "settings": {"stack_solve": True, **bad}})


LIM = Requirements(peak_power_w=1000.0, peak_torque_nm=10.0, base_speed_rpm=1000.0, max_speed_rpm=9000.0, max_outer_diameter_m=0.2, max_length_m=0.18, max_mass_kg=None)
BASE_LINE = dict(feasible=True, status="ok", failed_limits=[], not_run_limits=[], torque_ratio=1.5, power_ratio=1.5,
                 od_m=0.1, length_m=0.1, mass_kg=5.0, kind="design", thermal_reason="", thermal_rpm=None,
                 thermal_headroom_k=None)


@pytest.mark.parametrize("over, want", [
    ({"feasible": False, "failed_limits": ["rotor_stress"], "status": "no_winding"}, "rotor_stress"),
    ({"feasible": False, "status": "no_winding"}, "no winding"),
    ({"feasible": False, "thermal_reason": NO_STROKE, "thermal_rpm": 19890.4}, "no stroke at 19890 r/min"),
    ({"feasible": False, "thermal_reason": HOT_SPOT_ABOVE, "thermal_rpm": 6630.0}, "hot spot at 6630 r/min"),
    ({"feasible": False, "torque_ratio": 1.01, "power_ratio": 1.2}, "torque"),
    ({"feasible": False, "length_m": 0.19}, "length"),
    ({"feasible": True, "torque_ratio": 1.30, "power_ratio": 1.10, "od_m": 0.15}, "power"),
    ({"feasible": True, "torque_ratio": 1.30, "power_ratio": 1.30, "od_m": 0.199}, "OD"),
    ({"feasible": True, "kind": "rated", "thermal_headroom_k": 1.0}, "thermal"),
])
def test_binding_rule(over, want):
    assert binding({**BASE_LINE, **over}, LIM, 1.05) == want


@pytest.fixture
def ev_ok():
    z = np.zeros(3)
    env = Envelope(REQ_8.base_speed_rpm * np.array([1.0, 2.0, 3.0]), np.array([5.0, 4.0, 2.0]), np.array([500.0, 1200.0, 1900.0]),
                   *([z] * 7), None, *([z] * 3))
    return Evaluation("x", Design(machine=make_8_6(), mesh=MeshSettings(preset="screening")), "ok", "", 5.0, None, 1.2, 1.1, 5500.0, 1.0, 0.9, True, env, None)


def test_design_line_new_fields(ev_ok):
    d = design_line(ev_ok, RunKey(8.0, "jacket", 0), "h", 1.0, req=REQ_8, margin=1.05)
    assert d["torque_nm"] == ev_ok.envelope.torque[0] and d["power_w"] == ev_ok.envelope.power[-1]
    assert d["length_m"] == pytest.approx(active_length(ev_ok.design.machine))
    assert d["binding"] in ("torque", "power", "OD", "length", "mass")
    assert design_line(dataclasses.replace(ev_ok, envelope=None), RunKey(8.0, "jacket", 0), "h", 1.0,
                       req=REQ_8, margin=1.05)["torque_nm"] is None


def test_import_check():
    from srmapp.study import import_check
    base = dict(kind="design", ratio=1.0, cooling="j", seed=1, run_hash="h", srmapp_version="a", srmcore_version="c")
    assert import_check([base, {**base, "kind": "run"}]) == {"run_hashes": {"1-j-1": "h"}, "srmapp_version": "a",
                                                              "srmcore_version": "c"}
    for bad in ([base, {**base, "run_hash": "x"}], [{k: v for k, v in base.items() if k != "seed"}],
                [base, {**base, "srmapp_version": "b"}]):
        with pytest.raises(ValueError, match="line"):
            import_check(bad)


@pytest.mark.parametrize("key,value", [("bus_voltage_v", "abc"), ("phase_current_a", True), ("max_length_m", float("nan"))])
def test_study_spec_refuses_a_requirement_that_is_no_number(key, value):
    with pytest.raises(ValidationError, match=f"requirements.{key}"):
        StudySpec(**{**SWEEP, "requirements": {**REQ, key: value}})


@pytest.mark.parametrize("key,value", [("n_candidates", "200"), ("shortlist", 12.5), ("per_pole_set", True), ("preset", 3),
                                       ("stack_solve", "yes"), ("rated_allowance", "x")])
def test_study_spec_refuses_a_setting_of_the_wrong_type(key, value):
    with pytest.raises(ValidationError, match=f"settings.{key}"):
        StudySpec(**{**SWEEP, "settings": {**SWEEP.get("settings", {}), key: value}})


def test_study_spec_accepts_none_for_optional_values_only():
    StudySpec(**{**SWEEP, "requirements": {**REQ, "max_mass_kg": None, "continuous_power_w": None},
                 "settings": {**SWEEP.get("settings", {}), "per_pole_set": None}})
    with pytest.raises(ValidationError, match="requirements.bus_voltage_v"):
        StudySpec(**{**SWEEP, "requirements": {**REQ, "bus_voltage_v": None}})
    with pytest.raises(ValidationError, match="settings.shortlist"):
        StudySpec(**{**SWEEP, "settings": {**SWEEP.get("settings", {}), "shortlist": None}})


@pytest.mark.parametrize("boost", [dict(power_w=-1.0, bus_voltage_v=355.0, duration_s=10.0),
                                   dict(power_w=40e3, bus_voltage_v=355.0, duration_s=10.0, extra=1),
                                   dict(power_w=40e3, bus_voltage_v=500.0, duration_s=10.0)])
def test_study_spec_refuses_a_bad_boost(boost):
    with pytest.raises(ValidationError, match="boost"):
        StudySpec(**{**SWEEP, "requirements": {**REQ, "boost": boost}})


# --- shared search ---

from srmapp.cooling import EndSpray
from srmapp.study import SPRAY_ONLY_NOTE
import srmapp.study as study_mod

SPRAY = CoolingSetup(jacket=None, end_spray=EndSpray(inlet_c=60.0, flow_m3s=6.67e-5))
SHARED = STUDY.model_copy(update={"coolings": {"jacket": CoolingSetup(), "spray": SPRAY, "spray2": SPRAY.model_copy(
    update={"end_spray": EndSpray(inlet_c=60.0, flow_m3s=6.67e-5, rig="shaft_spray")})}, "seeds": (1, 2)})


def _run(spec, d, stop=lambda: False):
    d.mkdir(parents=True, exist_ok=True)
    run_all(spec, d, cache_dir=d / "c", workers=1, stop=stop)
    return read_lines(d / OUTPUT)


def _strip(line):
    return {k: v for k, v in line.items() if k not in ("seconds", "shared_from")}


def test_shared_search_runs_once_per_ratio_and_seed(tmp_path, fake_search):
    with mock.patch.object(study_mod, "run_search", wraps=study_mod.run_search) as rs:
        lines = _run(SHARED, tmp_path)
    assert rs.call_count == 2
    assert {d["cooling"] for d in lines if d["kind"] == "run"} == set(SHARED.coolings)
    rated = [(d["cooling"], d["id"]) for d in lines if d["kind"] == "rated"]
    assert len(rated) == len(set(rated)) and {c for c, _ in rated} == set(SHARED.coolings)


def test_derived_lines_equal_fresh_lines(tmp_path, fake_search):
    shared = _run(SHARED, tmp_path / "s")
    for cooling in SHARED.coolings:
        one = SHARED.model_copy(update={"coolings": {cooling: SHARED.coolings[cooling]}})
        fresh = [_strip(d) for d in _run(one, tmp_path / cooling) if d["kind"] in ("design", "run")]
        got = [_strip(d) for d in shared if d["cooling"] == cooling and d["kind"] in ("design", "run")]
        key = lambda d: (d["seed"], d["kind"], d.get("id", ""))
        assert sorted(got, key=key) == sorted(fresh, key=key)
    derived = [d for d in shared if d.get("shared_from") == "jacket"]
    assert derived and all(d["seconds"] == 0.0 for d in derived if d["kind"] == "design")


def test_derived_summary_key_fields_and_note(tmp_path, fake_search):
    lines = _run(SHARED, tmp_path)
    for cooling in SHARED.coolings:
        req = requirements_for(SHARED, 1.0, cooling)
        for seed in SHARED.seeds:
            (run,) = [d for d in lines if d["kind"] == "run" and (d["cooling"], d["seed"]) == (cooling, seed)]
            assert run["run_hash"] == run_hash(req, settings_for(SHARED, seed))
        notes = {d["cooling_note"] for d in lines if d["kind"] == "design" and d["cooling"] == cooling}
        assert notes == ({""} if cooling == "jacket" else {SPRAY_ONLY_NOTE})


def test_resume_while_deriving_writes_each_id_once(tmp_path, fake_search):
    full = _run(SHARED, tmp_path / "full")
    n = []

    def stop():   # stop at the first derived line of the later coolings
        return False

    real = study_mod.append_line

    def cut(path, line):
        real(path, line)
        if line.get("shared_from") and line["kind"] == "design" and not n:
            n.append(1)
            raise KeyboardInterrupt

    with mock.patch.object(study_mod, "append_line", cut), pytest.raises(KeyboardInterrupt):
        (tmp_path / "r").mkdir()
        run_all(SHARED, tmp_path / "r", cache_dir=tmp_path / "c", workers=1, stop=stop)
    again = _run(SHARED, tmp_path / "r")
    ids = [(d["cooling"], d["seed"], d["id"]) for d in again if d["kind"] == "design"]
    assert len(ids) == len(set(ids))
    assert sorted(ids) == sorted((d["cooling"], d["seed"], d["id"]) for d in full if d["kind"] == "design")


def test_coil_polarity_setting_reaches_the_search_and_the_hash():
    alt = STACK.model_copy(update={"settings": {**STACK.settings, "coil_polarity": "alternating"}})
    st = settings_for(alt, 0)
    assert st.coil_polarity == "alternating"
    assert run_hash(REQ_8, st) != run_hash(REQ_8, settings_for(STACK, 0))
    grouped = STACK.model_copy(update={"settings": {**STACK.settings, "coil_polarity": "grouped"}})
    assert run_hash(REQ_8, settings_for(grouped, 0)) == run_hash(REQ_8, settings_for(STACK, 0))


def test_study_spec_refuses_an_unknown_coil_polarity():
    with pytest.raises(ValidationError, match="settings.coil_polarity"):
        StudySpec(**{**SWEEP, "settings": {**SWEEP.get("settings", {}), "coil_polarity": "nsns"}})
    with pytest.raises(ValueError, match="coil_polarity"):
        SearchSettings(coil_polarity="nsns")


def test_finalist_inputs_carry_the_study_j_limit():
    from srmapp.study import finalist_inputs
    line = dict(ratio=1.0, cooling="jacket", seed=1,
                design=Design(machine=make_8_6(), mesh=MeshSettings(preset="screening")).model_dump(mode="json"))
    capped = STUDY.model_copy(update={"settings": {**STUDY.settings, "j_limit": 2.0e7}})
    inp = finalist_inputs(capped, line)
    assert inp.j_limit == 2.0e7 and inp.search_settings().j_limit == settings_for(capped, 1).j_limit
    plain = finalist_inputs(STUDY, line)   # default limits stay unset, so setup files of other studies do not change
    assert (plain.margin, plain.j_peak, plain.j_limit, plain.j_peak_max) == (None, None, None, None)
