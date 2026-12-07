import json
import threading
import time

import pytest

from conftest import make_8_6
from srmapp.case import CaseInputs
from srmapp.requirements import Requirements
from srmcore.model.design import Design, MeshSettings
from srmweb import jobs
from srmweb.config import Settings
from srmweb.jobs import JobRunner, QueueFull, run_job
from srmweb.schemas import SearchRequest
from srmweb.store import Store


def _settings(tmp_path, queue_max=10, workers=2):
    return Settings("127.0.0.1", 8000, tmp_path / "a.db", tmp_path / "cache", workers,
                    None, queue_max, tmp_path)


def _wait(store, job_id, statuses, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if store.get_job(job_id)["status"] in statuses:
            return store.get_job(job_id)
        time.sleep(0.01)
    raise AssertionError(store.get_job(job_id))


@pytest.fixture
def make(tmp_path):
    runners = []

    def _make(run_fn, **kw):
        store = Store(tmp_path / "a.db")
        runner = JobRunner(store, _settings(tmp_path, **kw), run_fn)
        runner.start()
        runners.append(runner)
        return store, runner

    yield _make
    for r in runners:
        r.stop()
    assert not [t for t in threading.enumerate() if t.name == "srmweb-jobs"]


def test_job_runs_and_stores_result(make):
    store, runner = make(lambda kind, req, rep, ctx: {"ok": 1})
    j = runner.submit("search", {"a": 1})
    _wait(store, j, {"done"})
    assert store.get_result(j) == {"ok": 1}


def test_jobs_run_one_at_a_time_fifo(make):
    log, active = [], []

    def fake(kind, req, rep, ctx):
        active.append(req["n"])
        assert len(active) == 1
        log.append(req["n"])
        time.sleep(0.1)
        active.pop()
        return {}

    store, runner = make(fake)
    a, b = runner.submit("search", {"n": 1}), runner.submit("search", {"n": 2})
    _wait(store, b, {"done"})
    assert log == [1, 2]


def test_cancel_sets_cancelled(make):
    def fake(kind, req, rep, ctx):
        while not rep.cancelled():
            time.sleep(0.01)
        return {"cancelled": True}

    store, runner = make(fake)
    j = runner.submit("search", {})
    _wait(store, j, {"running"})
    assert runner.cancel(j)
    assert _wait(store, j, {"cancelled"})["status"] == "cancelled"
    assert store.get_result(j) == {"cancelled": True}
    assert not runner.cancel(j)


def test_cancel_queued_job_is_skipped(make):
    gate = threading.Event()
    ran = []

    def fake(kind, req, rep, ctx):
        ran.append(req["n"])
        gate.wait(5)
        return {}

    store, runner = make(fake)
    a = runner.submit("search", {"n": 1})
    _wait(store, a, {"running"})
    b = runner.submit("search", {"n": 2})
    assert runner.cancel(b)
    assert store.get_job(b)["status"] == "cancelled"
    gate.set()
    _wait(store, a, {"done"})
    time.sleep(0.2)
    assert ran == [1] and store.get_job(b)["status"] == "cancelled"


def test_failure_records_error_and_worker_survives(make):
    def fake(kind, req, rep, ctx):
        if req.get("bad"):
            raise ValueError("boom")
        return {"ok": 1}

    store, runner = make(fake)
    j = runner.submit("search", {"bad": True})
    got = _wait(store, j, {"failed"})
    assert got["error"] == "ValueError: boom"
    k = runner.submit("search", {})
    _wait(store, k, {"done"})


def test_queue_full(make):
    gate = threading.Event()
    store, runner = make(lambda k, r, rep, ctx: gate.wait(5) and {}, queue_max=1)
    a = runner.submit("search", {})
    _wait(store, a, {"running"})
    runner.submit("search", {})
    with pytest.raises(QueueFull):
        runner.submit("search", {})
    gate.set()


def test_restart_marks_interrupted_and_requeues(tmp_path):
    store = Store(tmp_path / "a.db")
    r = store.create_job("search", {})
    store.set_status(r, "running")
    q = store.create_job("search", {"n": 1})
    runner = JobRunner(store, _settings(tmp_path), lambda k, req, rep, ctx: {"n": req["n"]})
    runner.start()
    try:
        assert store.get_job(r)["status"] == "interrupted"
        _wait(store, q, {"done"})
        assert store.get_result(q) == {"n": 1}
    finally:
        runner.stop()


def test_progress_version_increments(make):
    gate, seen, seen2, gate2 = (threading.Event() for _ in range(4))

    def fake(kind, req, rep, ctx):
        rep.progress(points_done=1)
        seen.set()
        gate.wait(5)
        rep.progress(points_done=2)
        seen2.set()
        gate2.wait(5)
        return {}

    store, runner = make(fake)
    j = runner.submit("search", {})
    assert seen.wait(5)
    v1, p1 = runner.progress(j)
    assert p1["points_done"] == 1 and p1["status"] == "running" and "elapsed_s" in p1
    gate.set()
    assert seen2.wait(5)
    v2, p2 = runner.progress(j)
    assert v2 > v1 and p2["points_done"] == 2
    gate2.set()
    _wait(store, j, {"done"})
    assert runner.progress(j) is None
    assert store.get_job(j)["progress"]["points_done"] == 2


def test_job_deleted_while_queued_is_skipped(make):
    gate = threading.Event()
    store, runner = make(lambda k, r, rep, ctx: gate.wait(5) and {"n": r["n"]})
    a = runner.submit("search", {"n": 1})
    _wait(store, a, {"running"})
    b = runner.submit("search", {"n": 2})
    store.delete_job(b)
    c = runner.submit("search", {"n": 3})
    gate.set()
    _wait(store, c, {"done"})
    assert store.get_job(b) is None


def test_stop_interrupts_running_job(tmp_path):
    store = Store(tmp_path / "a.db")
    started = threading.Event()

    def fake(kind, req, rep, ctx):
        started.set()
        while not rep.cancelled():
            time.sleep(0.01)
        return {"cancelled": True}

    runner = JobRunner(store, _settings(tmp_path), fake)
    runner.start()
    j = runner.submit("search", {})
    assert started.wait(5)
    runner.stop()
    assert store.get_job(j)["status"] == "interrupted"
    assert store.get_result(j) == {"cancelled": True}


@pytest.mark.slow
def test_real_search_job_in_thread(make, tmp_path):
    req = {"requirements": dict(peak_power_w=630.0, peak_torque_nm=2.0, base_speed_rpm=3000.0,
                                max_speed_rpm=6000.0),
           "settings": dict(n_candidates=2, shortlist=1, preset="screening"),
           "grid": [4, 3], "thermal": False}
    SearchRequest.model_validate(req)
    store, runner = make(lambda kind, r, rep, ctx: run_job(kind, r, rep, ctx))
    j = runner.submit("search", req)
    # The real search job took 1146 to 1158 s on slow run 45881425276 (2026-11-26).
    got = _wait(store, j, {"done", "failed", "cancelled"}, timeout=5400)
    assert got["status"] == "done", got
    result = store.get_result(j)
    json.dumps(result, allow_nan=False)
    assert result["evaluations"] and result["pareto_ids"] == []   # unrated, so nothing to rank on
    assert all("not thermally rated" in e["error"] for e in result["evaluations"] if e["status"] == "ok")


def _inputs() -> dict:
    req = Requirements(peak_power_w=1000.0, peak_torque_nm=3.2, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    design = Design(machine=make_8_6(), mesh=MeshSettings(preset="screening"))
    return CaseInputs(requirements=req, design=design).model_dump(mode="json")


def _real_runner(make, monkeypatch, evaluate=None, validate=None):
    """A runner that goes through run_job with `evaluate_design` / `validate_case` replaced."""
    if evaluate:
        monkeypatch.setattr(jobs, "evaluate_design", evaluate)
    if validate:
        monkeypatch.setattr(jobs, "validate_case", validate)
    holder = []
    store, runner = make(lambda kind, r, rep, ctx: run_job(kind, r, rep, ctx))
    holder.append(runner)
    return store, runner


class _Ev:
    def __init__(self, status="ok"):
        self.status = status


def test_evaluate_job_records_map_time(make, monkeypatch):
    def fake(inputs, *, case_id, progress, cancel, **kw):
        assert case_id == "c1" and not cancel()
        progress(1, 3)
        time.sleep(0.05)
        progress(3, 3)
        return _Ev()

    monkeypatch.setattr(jobs, "evaluation_json", lambda ev, **kw: {"status": ev.status})
    store, runner = _real_runner(make, monkeypatch, evaluate=fake)
    j = runner.submit("evaluate", {"case_id": "c1", "inputs": _inputs()})
    got = _wait(store, j, {"done", "failed"})
    assert got["status"] == "done", got
    (seconds,) = store.recent_map_times("screening")
    assert 0.04 < seconds < 5
    assert got["progress"]["points_total"] == 3
    assert got["case_id"] == "c1"


def test_evaluate_job_records_the_scan_per_winding_mode(make, monkeypatch):
    def fake(inputs, *, progress, on_scan, **kw):
        progress(3, 3)
        on_scan()
        time.sleep(0.05)
        return _Ev()

    monkeypatch.setattr(jobs, "evaluation_json", lambda ev, **kw: {"status": ev.status})
    store, runner = _real_runner(make, monkeypatch, evaluate=fake)
    j = runner.submit("evaluate", {"case_id": "c1", "inputs": _inputs()})
    got = _wait(store, j, {"done", "failed"})
    assert got["status"] == "done" and got["progress"]["message"] == "choosing the winding"
    (seconds,) = store.recent_scan_times("auto")
    assert 0.04 < seconds < 5 and store.recent_scan_times("fixed") == []
    fixed = _inputs() | {"winding": {"turns": 10}}
    j = runner.submit("evaluate", {"case_id": "c1", "inputs": fixed})
    _wait(store, j, {"done", "failed"})
    assert len(store.recent_scan_times("fixed")) == 1


def test_cached_map_records_a_scan_but_no_map_time(make, monkeypatch):
    def fake(inputs, *, on_scan, **kw):
        on_scan()
        return _Ev()

    monkeypatch.setattr(jobs, "evaluation_json", lambda ev, **kw: {"status": ev.status})
    store, runner = _real_runner(make, monkeypatch, evaluate=fake)
    j = runner.submit("evaluate", {"case_id": "c1", "inputs": _inputs()})
    assert _wait(store, j, {"done", "failed"})["status"] == "done"
    assert len(store.recent_scan_times("auto")) == 1 and store.recent_map_times("screening") == []


def test_evaluation_of_a_deleted_case_is_not_attached(make, monkeypatch):
    monkeypatch.setattr(jobs, "evaluation_json", lambda ev, **kw: {"status": ev.status})
    store, runner = _real_runner(make, monkeypatch, evaluate=lambda inputs, **kw: _Ev())
    j = runner.submit("evaluate", {"case_id": "gone", "inputs": _inputs()})
    assert _wait(store, j, {"done", "failed"})["status"] == "done"
    assert store.case_result("gone", "evaluate") is None and store.get_result(j) == {"status": "ok"}


def test_partial_map_records_no_time(make, monkeypatch):
    def fake(inputs, *, progress, **kw):
        progress(1, 3)
        time.sleep(0.02)
        progress(2, 3)
        return _Ev()

    monkeypatch.setattr(jobs, "evaluation_json", lambda ev, **kw: {"status": ev.status})
    store, runner = _real_runner(make, monkeypatch, evaluate=fake)
    j = runner.submit("evaluate", {"case_id": "c1", "inputs": _inputs()})
    assert _wait(store, j, {"done", "failed"})["status"] == "done"
    assert store.recent_map_times("screening") == []


def test_evaluate_job_result_belongs_to_the_case(make, monkeypatch):
    monkeypatch.setattr(jobs, "evaluation_json", lambda ev, **kw: {"status": ev.status})
    store, runner = _real_runner(make, monkeypatch, evaluate=lambda inputs, **kw: _Ev())
    case = store.create_case(origin="edit", inputs={}, label="e", stale=True)
    j = runner.submit("evaluate", {"case_id": case, "inputs": _inputs()})
    _wait(store, j, {"done"})
    assert store.case_result(case, "evaluate") == {"status": "ok"}
    got = store.get_case(case)
    assert got["stale"] is False and got["job_id"] == j
    assert store.recent_map_times("screening") == []  # no map points were reported


def test_cancelled_evaluate_keeps_case_stale_and_records_no_time(make, monkeypatch):
    def fake(inputs, *, progress, **kw):
        progress(1, 3)
        progress(2, 3)
        return _Ev("cancelled")

    store, runner = _real_runner(make, monkeypatch, evaluate=fake)
    case = store.create_case(origin="edit", inputs={}, label="e", stale=True)
    j = runner.submit("evaluate", {"case_id": case, "inputs": _inputs()})
    _wait(store, j, {"cancelled"})
    assert store.get_case(case)["stale"] is True
    assert store.case_result(case, "evaluate") is None
    assert store.get_result(j) == {"cancelled": True}
    assert store.recent_map_times("screening") == []


def test_evaluate_job_value_error_fails_with_message(make, monkeypatch):
    def fake(inputs, **kw):
        raise ValueError("no winding fits")

    store, runner = _real_runner(make, monkeypatch, evaluate=fake)
    j = runner.submit("evaluate", {"case_id": "c", "inputs": _inputs()})
    assert _wait(store, j, {"failed"})["error"] == "ValueError: no winding fits"


def test_validate_job_stores_case_result(make, monkeypatch):
    store, runner = _real_runner(make, monkeypatch, validate=lambda inputs, **kw: {"label": None, "x": float("nan")})
    case = store.create_case(origin="edit", inputs={}, label="e", stale=True)
    j = runner.submit("validate", {"case_id": case, "inputs": _inputs()})
    got = _wait(store, j, {"done"})
    assert got["progress"]["message"] == "validating (about 1 h)"
    assert store.case_result(case, "validate") == {"label": None, "x": None}
    assert store.get_case(case)["stale"] is True  # validation does not evaluate


def test_job_with_bad_request_fails(make):
    store, runner = make(lambda kind, r, rep, ctx: run_job(kind, r, rep, ctx))
    j = runner.submit("evaluate", {"case_id": "c"})
    assert _wait(store, j, {"failed"})["error"].startswith("ValidationError")
    j = runner.submit("bogus", {})
    assert "unknown job kind" in _wait(store, j, {"failed"})["error"]


def _lane_fakes(gate):
    def fake(kind, req, rep, ctx):
        if kind == "animate":
            return {"quick": 1}
        gate.wait(5)
        return {"main": 1}
    return fake


def test_quick_job_runs_while_a_main_job_runs(make):
    gate = threading.Event()
    store, runner = make(_lane_fakes(gate))
    main = runner.submit("search", {})
    _wait(store, main, {"running"})
    quick = runner.submit("animate", {})
    _wait(store, quick, {"done"})
    assert store.get_job(main)["status"] == "running"
    gate.set()
    _wait(store, main, {"done"})


def test_queue_cap_is_per_lane(make):
    gate = threading.Event()
    store, runner = make(lambda k, r, rep, ctx: gate.wait(5) and {}, queue_max=1)
    _wait(store, runner.submit("search", {}), {"running"})
    runner.submit("search", {})
    _wait(store, runner.submit("animate", {}), {"running"})
    runner.submit("animate", {})
    with pytest.raises(QueueFull):
        runner.submit("animate", {})
    with pytest.raises(QueueFull):
        runner.submit("search", {})
    assert runner.busy() and runner.busy("quick")
    gate.set()


def test_start_requeues_each_lane(tmp_path):
    store = Store(tmp_path / "a.db")
    a, b = store.create_job("search", {}), store.create_job("animate", {})
    runner = JobRunner(store, _settings(tmp_path), lambda k, r, rep, ctx: {"k": k})
    runner.start()
    try:
        _wait(store, a, {"done"})
        _wait(store, b, {"done"})
        assert store.get_result(b) == {"k": "animate"}
    finally:
        runner.stop()


def test_study_and_evaluate_run_together_second_study_queues(make):
    gate = threading.Event()

    def run_fn(kind, req, rep, ctx):
        gate.wait(5)
        return {}
    store, runner = make(run_fn)
    s1, s2 = runner.submit("study", {"study_id": "a"}), runner.submit("study", {"study_id": "b"})
    ev = runner.submit("evaluate", {"case_id": "c"})
    _wait(store, s1, ("running",))
    _wait(store, ev, ("running",))
    assert store.get_job(s2)["status"] == "queued" and runner.queue_position(s2) == 1
    gate.set()


def test_study_eta_rules():
    assert jobs.study_eta([10, 20, 30], [99], 4, 100, 1) == 20 * 4 + 100
    assert jobs.study_eta([10], [50, 70], 2, 0, 0) == 120
    assert jobs.study_eta([], [], 2, 100, 1) is None
    assert jobs.study_eta([], ["x", None, True, float("nan"), 60], 2, 0, 0) == 120   # non-numbers are ignored


def test_lane_states(make):
    gate = threading.Event()
    store, runner = make(lambda kind, req, rep, ctx: (gate.wait(5), {})[1])
    s = runner.submit("study", {"study_id": "a"})
    e1, e2 = runner.submit("evaluate", {"case_id": "c"}), runner.submit("evaluate", {"case_id": "d"})
    _wait(store, s, ("running",)); _wait(store, e1, ("running",))
    assert runner.lane_states() == {"main": (e1, 1), "quick": (None, 0), "study": (s, 0)}
    gate.set()
