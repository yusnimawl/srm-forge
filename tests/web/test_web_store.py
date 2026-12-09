import json
import sqlite3
from contextlib import closing

import pytest
from pathlib import Path

from srmweb.store import Store


def test_roundtrip_and_order(tmp_path):
    s = Store(tmp_path / "a.db")
    a = s.create_job("search", {"n": 1})
    b = s.create_job("evaluate", {"n": 2})
    job = s.get_job(a)
    assert job["request"] == {"n": 1} and job["status"] == "queued"
    assert job["started"] is None and job["finished"] is None and job["created"]
    assert s.get_job("nope") is None
    jobs = s.list_jobs()
    assert [j["id"] for j in jobs] == [b, a] and "request" not in jobs[0]


def test_status_timestamps_and_progress(tmp_path):
    s = Store(tmp_path / "a.db")
    j = s.create_job("search", {})
    s.set_status(j, "running")
    assert s.get_job(j)["started"] and not s.get_job(j)["finished"]
    s.set_progress(j, {"points_done": 3})
    s.set_status(j, "failed", error="ValueError: x")
    got = s.get_job(j)
    assert got["finished"] and got["error"] == "ValueError: x"
    assert got["progress"] == {"points_done": 3}


def test_result_nan_and_delete(tmp_path):
    s = Store(tmp_path / "a.db")
    j = s.create_job("search", {})
    with pytest.raises(ValueError):
        s.put_result(j, {"x": float("nan")}, kind="search")
    s.put_result(j, {"x": 1}, kind="search")
    assert s.get_result(j) == {"x": 1}
    assert s.delete_job(j) is True and s.delete_job(j) is False
    assert s.get_result(j) is None and s.get_job(j) is None


def test_mark_running_interrupted(tmp_path):
    s = Store(tmp_path / "a.db")
    r, q = s.create_job("search", {}), s.create_job("search", {})
    s.set_status(r, "running")
    assert s.mark_running_interrupted() == 1
    assert s.get_job(r)["status"] == "interrupted" and s.get_job(r)["finished"]
    assert s.get_job(q)["status"] == "queued"


def test_schema_mismatch(tmp_path):
    p = tmp_path / "a.db"
    Store(p)
    con = sqlite3.connect(p)
    con.execute("PRAGMA user_version = 5")
    con.commit()
    con.close()
    with pytest.raises(RuntimeError, match="database schema 5 != expected 4"):
        Store(p)


_V1_DDL = """
CREATE TABLE jobs (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, request TEXT NOT NULL,
    status TEXT NOT NULL, progress TEXT, error TEXT,
    created TEXT NOT NULL, started TEXT, finished TEXT);
CREATE TABLE cases (
    id TEXT PRIMARY KEY, job_id TEXT NOT NULL, parent_case_id TEXT,
    origin TEXT NOT NULL, label TEXT, inputs TEXT NOT NULL, flag TEXT,
    comment TEXT, show_in_graphs INTEGER NOT NULL DEFAULT 1,
    stale INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
CREATE TABLE results (
    job_id TEXT NOT NULL, case_id TEXT, body TEXT NOT NULL);
CREATE INDEX results_job ON results (job_id);
CREATE INDEX cases_job ON cases (job_id);
"""


def _v1_file(path, extra=""):
    with closing(sqlite3.connect(path)) as con:
        con.executescript(_V1_DDL + extra)
        con.execute("INSERT INTO jobs (id, kind, request, status, created)"
                    " VALUES ('j1', 'search', '{\"n\": 1}', 'done', 't')")
        con.execute("INSERT INTO results (job_id, body) VALUES ('j1', '{\"x\": 1}')")
        con.execute("PRAGMA user_version = 1")
        con.commit()


def _version(path):
    with closing(sqlite3.connect(path)) as con:
        return con.execute("PRAGMA user_version").fetchone()[0]


def test_v1_database_migrates_and_keeps_runs(tmp_path):
    p = tmp_path / "v1.db"
    _v1_file(p)
    s = Store(p)
    assert _version(p) == 4
    assert s.get_job("j1")["request"] == {"n": 1}
    assert s.get_result("j1") == {"x": 1}
    with closing(sqlite3.connect(p)) as con:
        assert con.execute("SELECT kind FROM results WHERE job_id = 'j1'").fetchone()[0] == "search"
    c = s.create_case(origin="reference", inputs={}, label="r", stale=True)
    assert s.get_case(c)["show_in_graphs"] is False
    s.add_map_time("full", 1.0)
    s.add_scan_time("auto", 1.0)
    Store(p)  # reopening a v2 file is a no-op
    assert s.get_result("j1") == {"x": 1}


def test_failed_migration_leaves_v1_file_intact(tmp_path):
    p = tmp_path / "v1.db"
    _v1_file(p, "CREATE TABLE map_times (preset TEXT);")  # blocks the v2 DDL
    with pytest.raises(sqlite3.Error):
        Store(p)
    assert _version(p) == 1
    with closing(sqlite3.connect(p)) as con:
        assert con.execute("SELECT body FROM results WHERE job_id = 'j1'").fetchone()
        assert "kind" not in [r[1] for r in con.execute("PRAGMA table_info(results)")]


def test_case_roundtrip_and_update(tmp_path):
    s = Store(tmp_path / "a.db")
    parent = s.create_case(origin="candidate", inputs={"a": 1}, label="p", stale=False)
    c = s.create_case(origin="edit", inputs={"a": [1, 2]}, label="e",
                      parent_case_id=parent, stale=True)
    got = s.get_case(c)
    assert got["inputs"] == {"a": [1, 2]} and got["parent_case_id"] == parent
    assert got["stale"] is True and got["show_in_graphs"] is False
    assert got["job_id"] is None and got["flag"] is None and got["created"]
    assert s.get_case("nope") is None
    assert [x["id"] for x in s.list_cases()] == [c, parent]
    assert s.update_case(c, label="x", flag="good", comment="hi",
                         show_in_graphs=True, inputs={"b": 2}, stale=False) is True
    got = s.get_case(c)
    assert (got["label"], got["flag"], got["comment"]) == ("x", "good", "hi")
    assert got["show_in_graphs"] is True and got["stale"] is False
    assert got["inputs"] == {"b": 2}
    with pytest.raises(ValueError):
        s.update_case(c, origin="import")
    assert s.get_case(c)["origin"] == "edit"
    assert s.update_case("nope", label="x") is False


def test_attach_evaluation_marks_a_stale_case_evaluated_once(tmp_path):
    s = Store(tmp_path / "a.db")
    c = s.create_case(origin="edit", inputs={}, label="e", stale=True)
    j = s.create_job("evaluate", {"case_id": c})
    assert s.attach_evaluation(c, j, {"v": 1}) is True
    got = s.get_case(c)
    assert got["stale"] is False and got["job_id"] == j
    assert s.case_result(c, "evaluate") == {"v": 1}
    assert s.case_result(c, "validate") is None
    s.put_result(None, {"v": 2}, kind="validate", case_id=c)
    j2 = s.create_job("evaluate", {"case_id": c})
    assert s.attach_evaluation(c, j2, {"v": 3}) is False      # an evaluated case never changes
    assert s.case_result(c, "evaluate") == {"v": 1} and s.get_case(c)["job_id"] == j
    assert s.get_result(j2) == {"v": 3}                       # the body stays the job's own result
    assert s.case_result(c, "validate") == {"v": 2}


def test_attach_evaluation_to_a_deleted_case_leaves_no_orphan(tmp_path):
    s = Store(tmp_path / "a.db")
    c = s.create_case(origin="edit", inputs={}, label="e", stale=True)
    s.delete_case(c)
    j = s.create_job("evaluate", {"case_id": c})
    assert s.attach_evaluation(c, j, {"v": 1}) is False
    assert s.case_result(c, "evaluate") is None and s.get_result(j) == {"v": 1}


def test_put_result_does_not_attach_evaluations(tmp_path):
    s = Store(tmp_path / "a.db")
    with pytest.raises(ValueError):
        s.put_result("j", {}, kind="evaluate", case_id="c")


def test_get_result_ignores_case_results(tmp_path):
    s = Store(tmp_path / "a.db")
    c = s.create_case(origin="edit", inputs={}, label="e", stale=True)
    j = s.create_job("evaluate", {})
    s.attach_evaluation(c, j, {"case": 1})
    assert s.get_result(j) is None
    s.put_result(j, {"run": 1}, kind="search")
    assert s.get_result(j) == {"run": 1}


def test_delete_job_keeps_cases(tmp_path):
    s = Store(tmp_path / "a.db")
    j = s.create_job("evaluate", {})
    c = s.create_case(origin="edit", inputs={}, label="e", job_id=j, stale=True)
    s.attach_evaluation(c, j, {"case": 1})
    s.put_result(j, {"run": 1}, kind="search")
    assert s.delete_job(j) is True
    assert s.get_result(j) is None
    assert s.get_case(c)["job_id"] == j
    assert s.case_result(c, "evaluate") == {"case": 1}


def test_delete_case_removes_its_results(tmp_path):
    s = Store(tmp_path / "a.db")
    c = s.create_case(origin="edit", inputs={}, label="e", stale=True)
    s.put_result(None, {"v": 1}, kind="validate", case_id=c)
    assert s.delete_case(c) is True and s.delete_case(c) is False
    assert s.get_case(c) is None and s.case_result(c, "validate") is None


def test_case_jobs(tmp_path):
    s = Store(tmp_path / "a.db")
    c = s.create_case(origin="edit", inputs={}, label="e", stale=True)
    a = s.create_job("evaluate", {"case_id": c})
    s.create_job("evaluate", {"case_id": "other"})
    s.create_job("search", {})
    b = s.create_job("validate", {"case_id": c})
    assert [j["id"] for j in s.case_jobs(c)] == [b, a]


def test_recent_scan_times(tmp_path):
    s = Store(tmp_path / "a.db")
    for i in range(7):
        s.add_scan_time("auto", float(i))
    s.add_scan_time("fixed", 99.0)
    assert s.recent_scan_times("auto") == [6.0, 5.0, 4.0, 3.0, 2.0]
    assert s.recent_scan_times("fixed", 3) == [99.0]
    assert s.recent_scan_times("other") == []


def test_recent_map_times(tmp_path):
    s = Store(tmp_path / "a.db")
    for i in range(7):
        s.add_map_time("full", float(i))
    s.add_map_time("screening", 99.0)
    assert s.recent_map_times("full") == [6.0, 5.0, 4.0, 3.0, 2.0]
    assert s.recent_map_times("full", 2) == [6.0, 5.0]
    assert s.recent_map_times("screening") == [99.0]
    assert s.recent_map_times("reference") == []


def test_unknown_origin_and_kind_rejected(tmp_path):
    s = Store(tmp_path / "a.db")
    with pytest.raises(ValueError, match="origin"):
        s.create_case(origin="bogus", inputs={}, label="x", stale=True)
    with pytest.raises(ValueError, match="result kind"):
        s.put_result("j", {}, kind="bogus")


def test_v2_store_migrates_to_v4(tmp_path):
    p = tmp_path / "v2.db"
    s = Store(p)
    s.add_scan_time("auto", 5.0)
    with closing(sqlite3.connect(p)) as con:
        con.execute("DROP TABLE rating_times")
        con.execute("DROP TABLE studies")
        con.execute("PRAGMA user_version = 2")
        con.commit()
    s = Store(p)
    assert _version(p) == 4
    assert s.recent_scan_times("auto") == [5.0]
    assert s.recent_rating_times("screening") == []
    s.add_rating_time("screening", 7.0)
    s.add_rating_time("screening", 9.0)
    assert s.recent_rating_times("screening") == [9.0, 7.0]


def test_v3_store_migrates_to_v4(tmp_path):
    p = tmp_path / "v3.db"
    s = Store(p)
    job_id = s.create_job("search", {"a": 1})
    case_id = s.create_case(origin="import", inputs={}, label="x", stale=True)
    with closing(sqlite3.connect(p)) as con:
        con.execute("DROP TABLE studies")
        con.execute("PRAGMA user_version = 3")
        con.commit()
    s = Store(p)
    assert _version(p) == 4
    assert s.get_job(job_id) is not None and s.get_case(case_id) is not None
    assert s.list_studies() == []


def test_study_record_and_folder(tmp_path):
    store = Store(tmp_path / "a.db")
    s = store.create_study(name="bike", origin="run", spec={"name": "bike"}, root=tmp_path / "studies")
    assert Path(s["dir"]).is_dir() and store.get_study(s["id"])["spec"] == {"name": "bike"}
    store.set_study_job(s["id"], "j1")
    assert store.get_study(s["id"])["job_id"] == "j1"
    assert [x["id"] for x in store.list_studies()] == [s["id"]]
    assert store.delete_study(s["id"], tmp_path / "studies") and not Path(s["dir"]).exists()
    assert not store.delete_study(s["id"], tmp_path / "studies") and store.get_study(s["id"]) is None
    with pytest.raises(ValueError, match="origin"):
        store.create_study(name="x", origin="bogus", spec=None, root=tmp_path / "studies")


def test_recent_design_seconds_by_preset(tmp_path):
    store = Store(tmp_path / "a.db")
    root = tmp_path / "studies"

    def make(preset, rows):
        s = store.create_study(name=preset, origin="run", spec={"settings": {"preset": preset}}, root=root)
        (Path(s["dir"]) / "search.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows))

    make("screening", [{"kind": "design", "seconds": 10.0}, {"kind": "summary", "seconds": 99.0}])
    make("full", [{"kind": "design", "seconds": 500.0}])
    make("screening", [{"kind": "design", "seconds": 20.0}, {"kind": "design", "seconds": 30.0}])
    assert store.recent_design_seconds("screening", 2) == [30.0, 20.0]
    assert store.recent_design_seconds("screening", 5) == [30.0, 20.0, 10.0]
    assert store.recent_design_seconds("full") == [500.0]


def test_recent_design_seconds_skips_broken_file(tmp_path):
    store = Store(tmp_path / "a.db")
    root = tmp_path / "studies"
    spec = {"settings": {"preset": "screening"}}
    good = store.create_study(name="g", origin="run", spec=spec, root=root)
    (Path(good["dir"]) / "search.jsonl").write_text('{"kind": "design", "seconds": 4.0}\n')
    bad = store.create_study(name="b", origin="import", spec=spec, root=root)
    (Path(bad["dir"]) / "search.jsonl").write_text('{"kind": "design", "seconds": 1.0}\nnot json\n[1]\n')
    assert store.recent_design_seconds("screening") == [4.0]


def test_delete_study_keeps_folder_outside_root(tmp_path):
    store = Store(tmp_path / "a.db")
    s = store.create_study(name="x", origin="run", spec=None, root=tmp_path / "studies")
    outside = tmp_path / "precious"
    outside.mkdir()
    with closing(sqlite3.connect(store.path)) as con:
        con.execute("UPDATE studies SET dir = ?", (str(outside),))
        con.commit()
    assert store.delete_study(s["id"], tmp_path / "studies")
    assert outside.is_dir() and store.get_study(s["id"]) is None
