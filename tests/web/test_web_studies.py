"""Study routes: create, list, designs, SSE, resume/cancel/delete, exports, the bike preset and the study cache."""
import json
import threading
import time
from pathlib import Path

import pytest
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from srmapp.cooling import CoolingSetup
from srmapp.study import OUTPUT, RunKey, StudySpec, design_line, requirements_for, run_hash, settings_for
from srmweb.api import create_app
from srmweb.config import Settings
from srmweb.jobs import JobRunner
from web_support import evaluation

SPEC = StudySpec(name="t", requirements=dict(peak_power_w=630.0),
                 speed=dict(wheel_rpm=9000.0, base_share=1 / 3, ratios=(1.0,)),
                 coolings={"jacket": CoolingSetup()}, seeds=(1,), settings=dict(n_candidates=12, shortlist=3),
                 finalists=2).model_dump(mode="json")


def _line(spec, ratio, cooling, seed, ident, kind="design", rhash=None, **over):
    s = StudySpec.model_validate(spec)
    req = requirements_for(s, ratio, cooling)
    h = rhash or run_hash(req, settings_for(s, seed))
    d = design_line(evaluation(ident), RunKey(ratio, cooling, seed), h, 1.5, req=req, margin=1.1, kind=kind,
                    loss_only=True, rank=1 if kind == "rated" else None)
    return {**d, "feasible": True, "nominal_holds": True, **over}


def _write(study, lines, tail=b""):
    with open(Path(study["dir"]) / OUTPUT, "ab") as f:
        for d in lines:
            f.write((json.dumps(d) + "\n").encode())
        f.write(tail)


@pytest.fixture
def gate():
    ev = threading.Event()
    yield ev
    ev.set()


@pytest.fixture
def make(tmp_path, monkeypatch, gate):
    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path / "volatile")
    clients = []

    def _make(blocking=False):
        def run_fn(kind, req, rep, ctx):
            if blocking:
                gate.wait(10)
            return {"study_id": req.get("study_id"), "finished": True}
        s = Settings("127.0.0.1", 8000, tmp_path / "a.db", tmp_path / "cache", 1, None, 10, tmp_path / "nostatic",
                     tmp_path / "studies")
        c = TestClient(create_app(s, runner_factory=lambda store, st: JobRunner(store, st, run_fn=run_fn)))
        c.__enter__()
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def _wait(client, sid, active):
    end = time.time() + 10
    while time.time() < end:
        if (client.get(f"/api/studies/{sid}").json()["job"]["status"] in ("queued", "running")) == active:
            return
        time.sleep(0.02)
    raise AssertionError("job state did not change")


def _created(c, spec=SPEC):
    r = c.post("/api/studies", json=spec)
    assert r.status_code == 201, r.text
    return r.json()["study_id"]


def _study(c, sid):
    return c.app.state.store.get_study(sid)


@pytest.fixture
def client(make):
    return make()


@pytest.fixture
def study_with_lines(client):
    sid = _created(client)
    _wait(client, sid, False)
    _write(_study(client, sid), [_line(SPEC, 1.0, "jacket", 1, "c0"), _line(SPEC, 1.0, "jacket", 1, "c1"),
                                 _line(SPEC, 1.0, "jacket", 1, "c0", kind="rated")])
    return sid


def test_create_list_get_study(client):
    sid = _created(client)
    assert [s["id"] for s in client.get("/api/studies").json()] == [sid]
    got = client.get(f"/api/studies/{sid}").json()
    assert got["spec"]["name"] == "t" and got["job"]["kind"] == "study" and isinstance(got["report"], str)
    assert client.get("/api/studies/nope").status_code == 404


def test_bad_spec_gives_field_paths(client):
    r = client.post("/api/studies", json={**SPEC, "seeds": []})
    assert r.status_code == 422 and ["body", "seeds"] == r.json()["detail"][0]["loc"][:2]
    no_power = {**SPEC, "requirements": {}}
    assert client.post("/api/studies", json=no_power).status_code == 422


def test_volatile_cache_refused(tmp_path, make, monkeypatch):
    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path)
    assert make().post("/api/studies", json=SPEC).status_code == 422


def test_designs_after(client, study_with_lines):
    sid = study_with_lines
    all_ = client.get(f"/api/studies/{sid}/designs").json()
    assert len(all_) == 3
    rest = client.get(f"/api/studies/{sid}/designs?after={all_[0]['n']}").json()
    assert [d["n"] for d in rest] == [d["n"] for d in all_[1:]]


def test_design_line_out_accepts_old_line(client, study_with_lines):
    sid = study_with_lines
    _write(_study(client, sid), [{k: v for k, v in _line(SPEC, 1.0, "jacket", 1, "old").items()
                                  if k not in ("torque_nm", "binding", "length_m")}])
    last = client.get(f"/api/studies/{sid}/designs").json()[-1]
    assert last["torque_nm"] is None and last["binding"] is None


def test_design_line_out_carries_goal_fields(client, study_with_lines):
    sid = study_with_lines
    goals = dict(magnetic_only=True, cross_section="g", stack_index=1, torque_base_nm=2.5, power_top_w=700.0,
                 ripple=0.4, coupling_rel_base=-0.03, coupling_from="s0", coupled_meets=False,
                 goals_reason="coupled torque", backfilled=True, phases_on_base=1.5, phases_on_top=2.25, single_pulse=True)
    _write(_study(client, sid), [{**_line(SPEC, 1.0, "jacket", 1, "g-s1"), **goals}])
    last = client.get(f"/api/studies/{sid}/designs").json()[-1]
    assert {k: last[k] for k in goals} == goals
    first = client.get(f"/api/studies/{sid}/designs").json()[0]
    assert first["ripple"] is None and first["phases_on_base"] is None and first["single_pulse"] is None


def test_designs_route_ignores_torn_tail(client, study_with_lines):
    sid = study_with_lines
    before = client.get(f"/api/studies/{sid}/designs").json()
    _write(_study(client, sid), [], tail=b'{"kind": "de')
    assert client.get(f"/api/studies/{sid}/designs").json() == before


def _events(client, url, stop):
    """(event, data) pairs until `stop(event, data)` is true."""
    out = []
    with client.stream("GET", url) as r:
        name = None
        for raw in r.iter_lines():
            if raw.startswith("event: "):
                name = raw[7:]
            elif raw.startswith("data: "):
                out.append((name, json.loads(raw[6:])))
                if stop(*out[-1]):
                    break
    return out


def test_events_send_designs_then_end(client, study_with_lines):
    ev = _events(client, f"/api/studies/{study_with_lines}/events", lambda n, d: n == "end")
    names = [n for n, _ in ev]
    assert names[-1] == "end" and names.count("design") == 3
    assert "design" not in names[names.index("end"):]
    assert [d["n"] for n, d in ev if n == "design"] == sorted(d["n"] for n, d in ev if n == "design")


def test_events_after_resends_nothing_seen(make, gate):
    c = make(blocking=True)
    sid = _created(c)
    _write(_study(c, sid), [_line(SPEC, 1.0, "jacket", 1, f"c{i}") for i in range(4)])
    first = _events(c, f"/api/studies/{sid}/events", lambda n, d: n == "design" and d["id"] == "c1")
    last_n = [d["n"] for n, d in first if n == "design"][-1]
    _write(_study(c, sid), [_line(SPEC, 1.0, "jacket", 1, "c9")])
    nxt = _events(c, f"/api/studies/{sid}/events?after={last_n}", lambda n, d: n == "design" and d["id"] == "c9")
    assert [d["n"] for n, d in nxt if n == "design"][0] == last_n + 1


def test_resume_cancel_delete(make, gate, tmp_path):
    c = make(blocking=True)
    sid = _created(c)
    _wait(c, sid, True)
    cache = tmp_path / "cache-studies"
    cache.mkdir(parents=True)
    (cache / "x.npz").write_bytes(b"1")
    assert c.post(f"/api/studies/{sid}/resume").status_code == 409
    assert c.delete(f"/api/studies/{sid}").status_code == 409
    assert c.post(f"/api/studies/{sid}/cancel").status_code == 202
    gate.set()      # the fake job ignores the cancel flag
    _wait(c, sid, False)
    assert c.post(f"/api/studies/{sid}/cancel").status_code == 409
    r = c.post(f"/api/studies/{sid}/resume")
    assert r.status_code == 201 and r.json()["study_id"] == sid
    _wait(c, sid, False)
    folder = Path(_study(c, sid)["dir"])
    assert c.delete(f"/api/studies/{sid}").status_code == 204
    assert not folder.exists() and c.get(f"/api/studies/{sid}").status_code == 404
    assert (cache / "x.npz").exists()


def test_resume_refuses_changed_hash(client, study_with_lines):
    sid = study_with_lines
    _write(_study(client, sid), [_line(SPEC, 1.0, "jacket", 1, "z", rhash="bad")])
    r = client.post(f"/api/studies/{sid}/resume")
    assert r.status_code == 409 and "run_hash" in r.json()["detail"]


def test_resume_refuses_import(client):
    s = client.app.state.store.create_study(name="i", origin="import", spec=None,
                                            root=client.app.state.settings.studies_path())
    assert client.post(f"/api/studies/{s['id']}/resume").status_code == 409
    got = client.get(f"/api/studies/{s['id']}").json()
    assert got["status"] == "done" and got["spec"] is None and got["job"] is None


@pytest.fixture
def study_two_coolings(client):
    spec = {**SPEC, "coolings": {"jacket": {}, "oil": {}}}
    sid = _created(client, spec)
    _wait(client, sid, False)
    _write(_study(client, sid), [_line(spec, 1.0, "jacket", 1, "c0"), _line(spec, 1.0, "oil", 1, "c0")])
    return sid


def test_two_coolings_give_two_keys(client, study_two_coolings):
    sid = study_two_coolings
    keys = [d["key"] for d in client.get(f"/api/studies/{sid}/designs").json()]
    assert len(set(keys)) == 2 and keys[0].endswith("-c0")
    for k in keys:
        assert client.get(f"/api/studies/{sid}/designs/{k}/outline.svg").status_code == 200


def test_outline_setup_dxf_case(client, study_with_lines):
    sid = study_with_lines
    key = client.get(f"/api/studies/{sid}/designs").json()[0]["key"]
    base = f"/api/studies/{sid}/designs/{key}"
    svg = client.get(f"{base}/outline.svg")
    assert svg.headers["content-type"].startswith("image/svg+xml") and "<svg " in svg.text and "viewBox=" in svg.text
    assert "blue" not in svg.text.lower() and 'fill-rule="evenodd"' in svg.text
    setup = client.get(f"{base}/setup")
    assert setup.json()["schema"] == "srm-setup" and f"{key}.srm-setup.json" in setup.headers["content-disposition"]
    assert client.get(f"{base}/dxf").content.lstrip().startswith(b"0\nSECTION")
    made = client.post(f"{base}/case")
    assert made.status_code == 201
    assert made.json()["origin"] == "study" and made.json()["stale"] is True and key in made.json()["label"]
    assert client.get(f"/api/studies/{sid}/designs/nope/setup").status_code == 404


def test_rated_line_wins_for_a_key(client, study_with_lines):
    sid = study_with_lines
    key = client.get(f"/api/studies/{sid}/designs").json()[0]["key"]
    w = client.get(f"/api/studies/{sid}").json()["winners"][0]
    assert w["finalists"][0]["key"] == key


def test_bike_preset(client):
    r = client.get("/api/studies/presets/bike").json()
    assert r["spec"]["speed"]["ratios"] == [8, 12, 15]
    assert r["stack_target"] == pytest.approx(1.232) and r["resolved_margin"] == pytest.approx(1.05)
    assert r["design_seconds"] is None and r["rating_seconds"] > 0
    assert r["single_pulse"] is True and r["spec"].get("goals") is None   # a form default: the spec stays rated


def test_single_pulse_study_needs_magnetic_only(client):
    goals = {"single_pulse": True}
    r = client.post("/api/studies", json={**SPEC, "goals": goals})
    assert r.status_code == 422 and "magnetic-only" in r.text
    mag = {**SPEC, "rate": False, "goals": goals, "settings": {**SPEC["settings"], "j_limit": 20e6}}
    sid = _created(client, mag)
    assert client.get(f"/api/studies/{sid}").json()["spec"]["goals"]["single_pulse"] is True


def test_study_cache_size_and_clear(make, gate, tmp_path):
    c = make(blocking=True)
    cache = tmp_path / "cache-studies"
    cache.mkdir(parents=True)
    (cache / "a.npz").write_bytes(b"123")
    assert c.get("/api/settings/cache").json()["study"] == {"path": str(cache), "files": 1, "bytes": 3}
    sid = _created(c)
    _wait(c, sid, True)
    assert c.delete("/api/settings/study-cache").status_code == 409
    gate.set()
    _wait(c, sid, False)
    time.sleep(0.2)
    assert c.delete("/api/settings/study-cache").status_code == 204
    assert c.get("/api/settings/cache").json()["study"]["files"] == 0


def test_generic_job_resume_delegates_to_study(make, gate):
    c = make(blocking=True)
    sid = _created(c)
    _wait(c, sid, True)
    old = _study(c, sid)["job_id"]
    c.post(f"/api/studies/{sid}/cancel")
    gate.set()
    _wait(c, sid, False)
    c.app.state.store.set_status(old, "cancelled")
    r = c.post(f"/api/jobs/{old}/resume")
    assert r.status_code == 201 and r.json()["id"] != old
    assert _study(c, sid)["job_id"] == r.json()["id"]
    _wait(c, sid, False)
    c.app.state.store.set_status(r.json()["id"], "cancelled")
    _write(_study(c, sid), [_line(SPEC, 1.0, "jacket", 1, "z", rhash="bad")])
    assert c.post(f"/api/jobs/{r.json()['id']}/resume").status_code == 409


FIXTURE = Path(__file__).parent / "fixtures" / "study_import"
BIKE_SPEC = {**SPEC, "seeds": [1, 2]}


@pytest.fixture
def local(make):
    from starlette.testclient import TestClient
    return TestClient(make().app, client=("127.0.0.1", 50000))


def _folder(tmp_path, mutate=None):
    d = tmp_path / "run"
    d.mkdir()
    lines = (FIXTURE / OUTPUT).read_text().splitlines(keepends=True)
    if mutate:
        lines = mutate(lines)
    (d / OUTPUT).write_text("".join(lines))
    return d


def _post(c, path, spec=BIKE_SPEC):
    return c.post("/api/studies/import", json={"path": str(path), "name": "bike full", "spec": spec})


def test_import_fixture_folder(local):
    r = _post(local, FIXTURE)
    assert r.status_code == 201 and r.json()["job_id"] is None
    s = local.get(f"/api/studies/{r.json()['study_id']}").json()
    assert s["origin"] == "import" and s["status"] == "done" and len(s["provenance"]["run_hashes"]) == 2
    assert len(local.get(f"/api/studies/{s['id']}/designs").json()) == 5


def test_import_report_lists_seeds_finished(local):
    sid = _post(local, FIXTURE).json()["study_id"]
    row = next(r for r in local.get(f"/api/studies/{sid}").json()["report"].splitlines() if r.startswith("seeds finished"))
    assert row.split()[-1] == "1"


def test_import_broken_line_is_422(local, tmp_path):
    d = _folder(tmp_path, lambda ls: [*ls[:2], '{"kind\n', *ls[3:]])
    assert _post(local, d).status_code == 422


def test_import_two_hashes_one_key_is_422(local, tmp_path):
    d = _folder(tmp_path, lambda ls: [ls[0].replace(json.loads(ls[0])["run_hash"], "other"), *ls[1:]])
    assert _post(local, d).status_code == 422


def test_import_bad_path_and_foreign_key_are_422(local, tmp_path):
    assert _post(local, tmp_path / "missing").status_code == 422
    assert _post(local, FIXTURE, {**SPEC, "seeds": [7]}).status_code == 422


def test_import_copies_only_output_and_setups(local, tmp_path):
    d = _folder(tmp_path)
    (d / "lock").write_text("x")
    (d / "setups").mkdir()
    (d / "setups" / "a.json").write_text("{}")
    (tmp_path / "secret").write_text("s")
    (d / "setups" / "link").symlink_to(tmp_path / "secret")
    sid = _post(local, d).json()["study_id"]
    got = Path(_study(local, sid)["dir"])
    assert (got / "setups" / "a.json").exists() and not (got / "lock").exists()
    assert not (got / "setups" / "link").exists()


def test_import_refused_off_machine(make, tmp_path):
    from starlette.testclient import TestClient
    remote = TestClient(make().app, client=("10.0.0.9", 50000))
    assert _post(remote, FIXTURE).status_code == 403


def test_null_spec_routes_refuse_cleanly(local):
    sid = local.post("/api/studies/import", json={"path": str(FIXTURE), "name": "n"}).json()["study_id"]
    key = local.get(f"/api/studies/{sid}/designs").json()[0]["key"]
    assert local.get(f"/api/studies/{sid}/designs/{key}/setup").status_code == 409
    assert local.post(f"/api/studies/{sid}/designs/{key}/case").status_code == 409
    assert local.post(f"/api/studies/{sid}/resume").status_code == 409
    assert local.get(f"/api/studies/{sid}/designs/{key}/outline.svg").status_code == 200
    assert local.get(f"/api/studies/{sid}/designs/{key}/dxf").status_code == 200


def test_import_symlinked_output_is_422(local, tmp_path):
    d = tmp_path / "run"
    d.mkdir()
    (d / OUTPUT).symlink_to(FIXTURE / OUTPUT)
    assert _post(local, d).status_code == 422


def test_import_copy_failure_leaves_no_study(local, tmp_path, monkeypatch):
    def boom(self, data):
        raise OSError("disk full")
    monkeypatch.setattr(Path, "write_bytes", boom)
    with pytest.raises(OSError):
        _post(local, FIXTURE)
    assert local.get("/api/studies").json() == []


def test_import_stores_exactly_the_checked_bytes(local, tmp_path):
    d = _folder(tmp_path)
    with open(d / OUTPUT, "ab") as f:
        f.write(b'{"kind": "des')
    sid = _post(local, d).json()["study_id"]
    assert (Path(_study(local, sid)["dir"]) / OUTPUT).read_bytes() == (FIXTURE / OUTPUT).read_bytes()


def test_import_without_client_is_403(make, tmp_path):
    from starlette.testclient import TestClient
    c = make()
    c.app.state.settings = c.app.state.settings
    assert TestClient(c.app, client=("", 0)).post("/api/studies/import", json={"path": str(FIXTURE), "name": "n"}).status_code == 403


def test_bike_preset_has_three_coolings_and_boost(client):
    spec = client.get("/api/studies/presets/bike").json()["spec"]
    assert list(spec["coolings"]) == ["jacket", "spray_nozzle", "spray_shaft"]
    assert spec["coolings"]["spray_nozzle"]["jacket"] is None
    assert spec["requirements"]["peak_duration_s"] == 10.0 and spec["requirements"]["boost"]["power_w"] == 40000.0


def test_bad_boost_gives_422(client):
    req = {**SPEC["requirements"], "boost": {"power_w": -1.0, "bus_voltage_v": 355.0, "duration_s": 10.0}}
    assert client.post("/api/studies", json={**SPEC, "requirements": req}).status_code == 422


def test_bike_preset_posted_back_keeps_every_cooling(client):
    """The Generate form sends the preset's coolings back as it got them; the study must keep all three."""
    spec = client.get("/api/studies/presets/bike").json()["spec"]
    sid = _created(client, spec)
    assert client.get(f"/api/studies/{sid}").json()["spec"]["coolings"] == spec["coolings"]
