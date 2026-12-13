"""bike_search as a client of the web API: a real server on a free port with the fake search engine."""
import json
import socket
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

import numpy as np
import pytest

pytest.importorskip("uvicorn")
pytest.importorskip("fastapi")
import uvicorn  # noqa: E402

from srmapp import bike_search  # noqa: E402
from srmapp.bike_search import Client, main  # noqa: E402
from srmapp.drive.envelope import Envelope  # noqa: E402
from srmapp.evaluate import Evaluation  # noqa: E402
from srmweb.api import create_app  # noqa: E402
from srmweb.config import Settings  # noqa: E402

SMOKE = Path(__file__).resolve().parents[2] / "examples" / "bike_search_smoke.json"
FIXTURE = Path(__file__).resolve().parents[1] / "web" / "fixtures" / "study_import"


@dataclass
class Server:
    url: str


@pytest.fixture
def server(tmp_path, monkeypatch):
    def stage2(candidate, req, stage, **kw):
        kw["progress"](1, 4)
        env = Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3))
        return Evaluation(candidate.id, candidate.design, "ok", "", stage.mass.total, None, 1.2, 1.1, 5500.0,
                          5.5 / stage.mass.total, 0.9, True, env, None, em_peak_kw_per_kg=5.5 / stage.mass.total)

    def rate(inputs, *, case_id, **kw):
        kw["progress"] and kw["progress"](1, 2)
        return Evaluation(case_id, inputs.design, "ok", "", 5.0, None, 1.2, 1.1, 5500.0, 1.0, 0.9, True, None, None)

    monkeypatch.setattr("srmapp.study.VOLATILE_ROOT", tmp_path / "volatile")
    tok = tmp_path / "tok"
    tok.write_text("t\n")
    monkeypatch.setattr(bike_search, "TOKEN_FILE", tok)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    settings = Settings("127.0.0.1", port, tmp_path / "a.db", tmp_path / "cache", 1, "t", 10, tmp_path / "nostatic",
                        tmp_path / "studies")
    srv = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=stage2), \
            mock.patch("srmapp.study.evaluate_design", side_effect=rate), \
            mock.patch("srmapp.study.disk_low", lambda c: None):
        thread.start()
        deadline = time.monotonic() + 30
        while not srv.started:
            assert thread.is_alive() and time.monotonic() < deadline, "the test server did not start"
            time.sleep(0.02)
        yield Server(f"http://127.0.0.1:{port}")
        srv.should_exit = True
        thread.join(10)


@pytest.fixture
def spec_file(tmp_path):
    d = json.loads(SMOKE.read_text())
    d.update(wheel_rpm=9000.0, requirements=dict(peak_power_w=630.0), ratios=[1.0], seeds=[1], coolings={"jacket": {}},
             settings=dict(n_candidates=12, shortlist=3))
    p = tmp_path / "smoke.json"
    p.write_text(json.dumps(d))
    return p


def test_client_logs_in_from_token_file(server, tmp_path):
    (tmp_path / "tok2").write_text("t\n")
    assert Client(server.url, tmp_path / "tok2").get("/api/studies") == []
    with pytest.raises(SystemExit, match="401"):
        Client(server.url, tmp_path / "none").get("/api/studies")


def test_run_report_export(server, spec_file, tmp_path, capsys):
    main(["run", str(spec_file), "--url", server.url])
    out = capsys.readouterr().out
    assert "feasible=" in out and "rated" in out
    sid = out.splitlines()[0].split()[-1]
    main(["report", sid, "--url", server.url])
    assert "winner" in capsys.readouterr().out
    main(["export", sid, str(tmp_path / "x"), "--url", server.url])
    names = sorted(p.name for p in (tmp_path / "x").iterdir())
    assert len(names) == 2 and names[0].startswith("r1-jacket-1-") and names[1].startswith("r1-jacket-2-")


def test_export_names_finalists_and_winner(tmp_path, monkeypatch):
    study = {"winners": [{"ratio": 8.0, "cooling": "jacket", "winner": "8-jacket-0-ab12",
                          "finalists": [{"key": "8-jacket-0-ab12", "rank": 1}]}]}
    monkeypatch.setattr(Client, "__init__", lambda self, url, token_file=None: None)
    monkeypatch.setattr(Client, "get", lambda self, path: study)
    monkeypatch.setattr(Client, "download", lambda self, path: path.encode())
    main(["export", "sid", str(tmp_path)])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["r8-jacket-1-ab12.srm-setup.json",
                                                          "r8-jacket-winner.srm-setup.json"]


def test_backfill_subcommand_posts_to_the_route(monkeypatch, capsys):
    posted = []
    monkeypatch.setattr(Client, "__init__", lambda self, url, token_file=None: None)
    monkeypatch.setattr(Client, "post", lambda self, path, body: posted.append(path) or {"job_id": "j1"})
    main(["backfill", "sid"])
    assert posted == ["/api/studies/sid/backfill"] and capsys.readouterr().out.strip() == "backfill job j1"


def test_import_subcommand(server, capsys):
    main(["import", str(FIXTURE), "old run", "--url", server.url])
    sid = capsys.readouterr().out.split()[-1]
    assert Client(server.url, bike_search.TOKEN_FILE).get(f"/api/studies/{sid}")["origin"] == "import"


def test_full_spec_is_a_clean_exit(server, spec_file):
    d = json.loads(spec_file.read_text())
    d["loss_only"] = False
    spec_file.write_text(json.dumps(d))
    with pytest.raises(SystemExit, match="loss-only"):
        main(["run", str(spec_file), "--url", server.url])


@pytest.mark.parametrize("ending", ["closed", "reset"])
def test_dropped_stream_is_not_success(spec_file, monkeypatch, ending):
    def events(self, path):
        yield "progress", {}
        if ending == "reset":
            raise ConnectionResetError
    monkeypatch.setattr(Client, "__init__", lambda self, url, token_file=None: None)
    monkeypatch.setattr(Client, "post", lambda self, path, body: {"study_id": "s1"})
    monkeypatch.setattr(Client, "events", events)
    with pytest.raises(SystemExit, match="may still be running: s1"):
        main(["run", str(spec_file)])


@pytest.mark.parametrize("end, ok", [({"status": "done"}, True), ({"status": "failed", "error": "boom"}, False),
                                     ({"status": "cancelled"}, False), ({}, False)])
def test_run_exit_follows_job_status(spec_file, monkeypatch, end, ok):
    monkeypatch.setattr(Client, "__init__", lambda self, url, token_file=None: None)
    monkeypatch.setattr(Client, "post", lambda self, path, body: {"study_id": "s1"})
    monkeypatch.setattr(Client, "events", lambda self, path: iter([("end", end)]))
    if ok:
        main(["run", str(spec_file)])
        return
    with pytest.raises(SystemExit, match="study s1 ended") as e:
        main(["run", str(spec_file)])
    assert "boom" in str(e.value) or end.get("status") != "failed"


def test_ctrl_c_stops_following_cleanly(spec_file, monkeypatch, capsys):
    def events(self, path):
        raise KeyboardInterrupt
        yield
    monkeypatch.setattr(Client, "__init__", lambda self, url, token_file=None: None)
    monkeypatch.setattr(Client, "post", lambda self, path, body: {"study_id": "s1"})
    monkeypatch.setattr(Client, "events", events)
    main(["run", str(spec_file)])
    assert "keeps running" in capsys.readouterr().out


def test_default_url_precedence_and_env_file(tmp_path):
    f = tmp_path / "srmweb.env"
    f.write_text("# comment\nSRMWEB_TOKEN=secret\nSRMWEB_HOST=100.1.2.3\nSRMWEB_PORT=8123\n")
    assert bike_search.default_url({}, f) == "http://100.1.2.3:8123"
    assert bike_search.default_url({"SRMWEB_URL": "http://x:1"}, f) == "http://x:1"
    assert bike_search.default_url({"SRMWEB_HOST": "h"}, f) == "http://h:8000"
    assert bike_search.default_url({}, tmp_path / "missing") == "http://127.0.0.1:8000"


def test_default_url_env_file_quotes_export_and_unreadable(tmp_path):
    f = tmp_path / "e"
    f.write_text("export SRMWEB_HOST='100.1.2.3'\nSRMWEB_PORT=\"8123\"\n")
    assert bike_search.default_url({}, f) == "http://100.1.2.3:8123"
    f.write_bytes(b"\xff\xfe\x00bad")
    assert bike_search.default_url({}, f) == "http://127.0.0.1:8000"
    assert bike_search.default_url({}, tmp_path) == "http://127.0.0.1:8000"   # a directory cannot be read


def test_cannot_reach_hints_at_url():
    with pytest.raises(SystemExit, match=r"set SRMWEB_URL or pass --url"):
        Client("http://127.0.0.1:1", token_file=Path("/nonexistent")).get("/api/health")
