import json
from unittest import mock

import numpy as np
import pytest

from srmapp.cooling import CoolingSetup
from srmapp.drive.envelope import Envelope
from srmapp.evaluate import Evaluation
from srmapp.study import OUTPUT, RunHashMismatch, StudySpec, read_lines
from srmweb.config import Settings
from srmweb.jobs import JobContext, Reporter, run_study_job
from srmweb.schemas import StudyRequest
from srmweb.store import Store

STUDY = StudySpec(name="t", requirements=dict(peak_power_w=630.0),
                  speed=dict(wheel_rpm=9000.0, base_share=1 / 3, ratios=(1.0,)),
                  coolings={"jacket": CoolingSetup()}, seeds=(1,), settings=dict(n_candidates=12, shortlist=3),
                  finalists=2)


@pytest.fixture
def fake_search(monkeypatch, tmp_path):
    seen = []

    def stage2(candidate, req, stage, **kw):
        kw["progress"](1, 4)
        env = Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3))
        return Evaluation(candidate.id, candidate.design, "ok", "", stage.mass.total, None, 1.2, 1.1, 5500.0,
                          5.5 / stage.mass.total, 0.9, True, env, None, em_peak_kw_per_kg=5.5 / stage.mass.total)

    def rate(inputs, *, case_id, **kw):
        kw["progress"] and kw["progress"](1, 2)
        return Evaluation(case_id, inputs.design, "ok", "", 5.0, None, 1.2, 1.1, 5500.0, 1.0, 0.9, True, None, None)

    from srmapp import pipeline
    real = pipeline.run_search

    def spy(*a, **kw):
        seen.append(kw["cache_dir"])
        return real(*a, **kw)

    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path / "volatile")
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=stage2), \
            mock.patch("srmapp.study.evaluate_design", side_effect=rate), \
            mock.patch("srmapp.study.run_search", side_effect=spy), \
            mock.patch("srmapp.study.disk_low", lambda c: None):
        yield seen


def _setup(tmp_path, spec=STUDY):
    settings = Settings("127.0.0.1", 8000, tmp_path / "a.db", tmp_path / "cache", 1, None, 10, tmp_path,
                        tmp_path / "studies")
    store = Store(tmp_path / "a.db")
    study = store.create_study(name="t", origin="run", spec=spec.model_dump(mode="json"), root=settings.studies_path())
    rep = Reporter(store, "j", "study")
    return settings, store, study, rep, JobContext(settings, None)


def _run(tmp_path, study, rep, ctx):
    return run_study_job(StudyRequest(study_id=study["id"]), rep, ctx)


def test_study_job_writes_lines_and_progress(tmp_path, fake_search):
    settings, store, study, rep, ctx = _setup(tmp_path)
    assert _run(tmp_path, study, rep, ctx) == {"study_id": study["id"], "finished": True}
    kinds = {d["kind"] for d in read_lines(study["dir"] + "/" + OUTPUT)}
    assert {"design", "run"} <= kinds
    p = rep.snapshot()[1]
    assert p["designs_done"] > 0 and p["run_key"] == {"ratio": 1.0, "cooling": "jacket", "seed": 1}
    assert p["designs_total"] == 3 and p["rated_total"] == 2


def test_study_job_uses_study_cache(tmp_path, fake_search):
    settings, store, study, rep, ctx = _setup(tmp_path)
    _run(tmp_path, study, rep, ctx)
    assert fake_search and all(c == settings.study_cache_path() for c in fake_search)
    assert settings.study_cache_path() != settings.cache_dir


def test_study_job_repairs_tail_and_resumes(tmp_path, fake_search):
    settings, store, study, rep, ctx = _setup(tmp_path)
    n = []
    rep.cancelled = lambda: len(n) >= 1 or n.append(0) and False
    orig = rep.progress

    def stop_after_design(**f):
        orig(**f)
        if f.get("designs_done"):
            n.append(1)
    rep.progress = stop_after_design
    assert _run(tmp_path, study, rep, ctx) == {"cancelled": True}
    path = study["dir"] + "/" + OUTPUT
    with open(path, "ab") as f:
        f.write(b'{"kind": "des')
    settings, store2, _, rep2, ctx = _setup(tmp_path)
    rep2 = Reporter(store, "j2", "study")
    assert _run(tmp_path, study, rep2, ctx)["finished"]
    assert b'"kind": "des' not in open(path, "rb").read().replace(b'"kind": "design"', b"")
    ids = [d["id"] for d in read_lines(path) if d["kind"] == "design"]
    assert len(ids) == len(set(ids))


def test_study_job_low_disk_fails_with_message(tmp_path, fake_search, monkeypatch):
    monkeypatch.setattr("srmapp.study.disk_low", lambda d: 10 * 2**30)
    settings, store, study, rep, ctx = _setup(tmp_path)
    with pytest.raises(ValueError, match="below 60 GB"):
        _run(tmp_path, study, rep, ctx)


def test_study_job_refuses_changed_hash(tmp_path, fake_search):
    settings, store, study, rep, ctx = _setup(tmp_path)
    _run(tmp_path, study, rep, ctx)
    other = STUDY.model_copy(update={"settings": {**STUDY.settings, "shortlist": 99}})
    with store._db() as con:
        con.execute("UPDATE studies SET spec = ? WHERE id = ?", (json.dumps(other.model_dump(mode="json")), study["id"]))
    with pytest.raises(RunHashMismatch):
        _run(tmp_path, study, Reporter(store, "j3", "study"), ctx)


def test_study_job_imported_without_spec_refused(tmp_path):
    settings, store, study, rep, ctx = _setup(tmp_path)
    imp = store.create_study(name="i", origin="import", spec=None, root=settings.studies_path())
    with pytest.raises(ValueError, match="without a spec"):
        run_study_job(StudyRequest(study_id=imp["id"]), rep, ctx)


def test_raising_callback_does_not_fail_a_design(tmp_path, fake_search, monkeypatch):
    settings, store, study, rep, ctx = _setup(tmp_path)

    def boom(**f):
        raise RuntimeError("progress broke")
    monkeypatch.setattr(rep, "progress", boom)
    assert _run(tmp_path, study, rep, ctx)["finished"]
    lines = read_lines(study["dir"] + "/" + OUTPUT)
    assert all(d["status"] == "ok" for d in lines if d["kind"] in ("design", "rated"))
    assert any(d["kind"] == "rated" for d in lines)


def test_magnetic_only_study_counts_cross_sections_and_rates_nothing(tmp_path, monkeypatch):
    import dataclasses
    from srmapp.goals import Goals

    def stage2(candidate, req, stage, **kw):
        env = Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3))
        evs = [Evaluation(f"{candidate.id}-s{k}", candidate.design, "ok", "", stage.mass.total, None, 1.2, 1.1,
                          5500.0, 5.5, 0.9, True, env, None,
                          goals=Goals(candidate.id, k, 0.05, torque_base_nm=1.0, power_top_w=700.0, ripple=0.3,
                                      meets=True)) for k in range(2)]
        return dataclasses.replace(evs[0], sweep=(evs[1],))

    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path / "volatile")
    spec = STUDY.model_copy(update={"rate": False, "settings": {**STUDY.settings, "j_limit": 20e6}})
    settings, store, study, rep, ctx = _setup(tmp_path, spec)
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=stage2), \
            mock.patch("srmapp.study.evaluate_design", side_effect=AssertionError("no rating")), \
            mock.patch("srmapp.study.disk_low", lambda c: None):
        assert _run(tmp_path, study, rep, ctx)["finished"]
    lines = [d for d in read_lines(study["dir"] + "/" + OUTPUT) if d["kind"] == "design"]
    p = rep.snapshot()[1]
    assert p["rated_total"] == 0 and p["designs_done"] == len(lines) // 2
