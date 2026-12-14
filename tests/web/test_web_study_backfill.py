"""The study backfill route and job: srmapp.study.backfill on the study lane."""
import time
from unittest import mock

import pytest
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from srmapp.cooling import CoolingSetup
from srmapp.study import Backfill, StudySpec
from srmweb.api import create_app
from srmweb.config import Settings
from srmweb.jobs import LANE_OF, STEPS, JobContext, JobRunner, Reporter, run_study_backfill_job
from srmweb.schemas import StudyRequest
from srmweb.store import Store

SPEC = StudySpec(name="t", requirements=dict(peak_power_w=630.0),
                 speed=dict(wheel_rpm=9000.0, base_share=1 / 3, ratios=(1.0,)),
                 coolings={"jacket": CoolingSetup()}, seeds=(1,), settings=dict(n_candidates=12, shortlist=3),
                 finalists=2)


def _settings(tmp_path):
    return Settings("127.0.0.1", 8000, tmp_path / "a.db", tmp_path / "cache", 1, None, 10, tmp_path / "nostatic",
                    tmp_path / "studies")


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path / "volatile")
    clients, seen = [], []

    def _make(hold=None, fail_backfill=False):
        def run_fn(kind, req, rep, ctx):
            seen.append(kind)
            if hold is not None and kind == "study_backfill":
                hold.wait(10)
            if fail_backfill and kind == "study_backfill":
                raise ValueError("backfill failed")
            return {"study_id": req.get("study_id"), "finished": True}
        c = TestClient(create_app(_settings(tmp_path), runner_factory=lambda store, st: JobRunner(store, st, run_fn=run_fn)))
        c.__enter__()
        clients.append(c)
        return c, seen

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def _wait_done(c, job_id):
    end = time.time() + 10
    while time.time() < end:
        job = c.get(f"/api/jobs/{job_id}").json()
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def _study(c):
    r = c.post("/api/studies", json=SPEC.model_dump(mode="json"))
    assert r.status_code == 201
    sid = r.json()["study_id"]
    _wait_done(c, r.json()["job_id"])
    return sid


def test_backfill_route_runs_on_the_study_lane(make):
    c, seen = make()
    sid = _study(c)
    run_job = c.get(f"/api/studies/{sid}").json()["job_id"]
    r = c.post(f"/api/studies/{sid}/backfill")
    assert r.status_code == 201 and r.json()["study_id"] == sid
    job = _wait_done(c, r.json()["job_id"])
    assert job["kind"] == "study_backfill" and job["lane"] == "study" and job["status"] == "done"
    assert seen == ["study", "study_backfill"]
    study = c.get(f"/api/studies/{sid}").json()
    # the run stays the study's job; the backfill job is shown beside it
    assert study["job_id"] == run_job and study["job"]["id"] == run_job and study["status"] == "done"
    assert study["backfill_job"]["id"] == r.json()["job_id"] and study["backfill_job"]["status"] == "done"
    again = c.post(f"/api/jobs/{job['id']}/resume")
    assert again.status_code == 409   # a done job is not resumable
    assert LANE_OF["study_backfill"] == "study" and STEPS["study_backfill"] == ("queued", "backfill", "saved")


def test_backfill_refused_while_active_and_without_spec(make):
    import threading
    hold = threading.Event()
    c, _ = make(hold)
    sid = _study(c)
    first = c.post(f"/api/studies/{sid}/backfill")
    assert first.status_code == 201
    assert c.post(f"/api/studies/{sid}/backfill").status_code == 409
    assert c.post(f"/api/studies/{sid}/resume").status_code == 409
    assert c.delete(f"/api/studies/{sid}").status_code == 409
    assert c.get(f"/api/studies/{sid}").json()["status"] == "done"   # the run's status, not the backfill's
    hold.set()
    _wait_done(c, first.json()["job_id"])
    s = c.app.state.store.create_study(name="i", origin="import", spec=None, root=c.app.state.settings.studies_path())
    assert c.post(f"/api/studies/{s['id']}/backfill").status_code == 409
    assert c.post("/api/studies/nope/backfill").status_code == 404


def test_cancel_stops_a_running_backfill_and_leaves_the_run(make):
    import threading
    hold = threading.Event()
    c, _ = make(hold)
    sid = _study(c)
    bf = c.post(f"/api/studies/{sid}/backfill").json()["job_id"]
    end = time.time() + 10
    while c.get(f"/api/jobs/{bf}").json()["status"] != "running" and time.time() < end:
        time.sleep(0.02)
    assert c.post(f"/api/studies/{sid}/cancel").status_code == 202
    hold.set()
    _wait_done(c, bf)
    assert c.get(f"/api/studies/{sid}").json()["status"] == "done"


@pytest.mark.parametrize("status", ["cancelled", "interrupted", "failed"])
def test_backfill_needs_a_finished_run(make, status):
    c, seen = make()
    sid = _study(c)
    store = c.app.state.store
    store.set_status(store.get_study(sid)["job_id"], status)
    r = c.post(f"/api/studies/{sid}/backfill")
    assert r.status_code == 409 and "finished run" in r.json()["detail"] and status in r.json()["detail"]
    assert seen == ["study"]
    assert c.get(f"/api/studies/{sid}").json()["status"] == status


def test_a_failed_backfill_leaves_the_study_done(make):
    c, _ = make(fail_backfill=True)
    sid = _study(c)
    bf = c.post(f"/api/studies/{sid}/backfill").json()["job_id"]
    assert _wait_done(c, bf)["status"] == "failed"
    study = c.get(f"/api/studies/{sid}").json()
    assert study["status"] == "done" and study["backfill_job"]["status"] == "failed"
    assert c.post(f"/api/jobs/{bf}/resume").status_code == 201   # a failed backfill can run again


def test_backfill_job_reports_counts(tmp_path, monkeypatch):
    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path / "volatile")
    settings = _settings(tmp_path)
    store = Store(tmp_path / "a.db")
    study = store.create_study(name="t", origin="run", spec=SPEC.model_dump(mode="json"), root=settings.studies_path())
    rep = Reporter(store, "j", "study_backfill")

    def fake(spec, out_dir, *, cache_dir, workers, stop, progress):
        assert cache_dir == settings.study_cache_path() and str(out_dir) == study["dir"]
        progress(1, 2)
        progress(2, 2)
        return Backfill(1, 1, 1, {"design differs": 1})

    with mock.patch("srmweb.jobs.backfill", side_effect=fake):
        got = run_study_backfill_job(StudyRequest(study_id=study["id"]), rep, JobContext(settings, None))
    assert got == {"study_id": study["id"], "filled": 1, "missing": 1, "skipped": 1,
                   "skip_reasons": {"design differs": 1}}
    p = rep.snapshot()[1]
    assert p["step"] == "backfill" and (p["points_done"], p["points_total"]) == (2, 2)
