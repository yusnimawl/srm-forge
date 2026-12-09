import pytest
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from srmweb.api import create_app
from srmweb.config import Settings
from srmweb.monitor import read_disks, read_machine, read_units

APP = "sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice"
UNIT = {"memory.current": "5883170816\n", "memory.peak": "21477134336\n", "memory.high": "21474836480\n",
        "memory.stat": "anon 1932735283\nfile 3950435533\nkernel 1000\n", "memory.max": "25769803776\n", "memory.swap.current": "0\n", "memory.swap.max": "4294967296\n",
        "memory.events": "low 0\nhigh 7297\nmax 0\noom 0\noom_kill 0\noom_group_kill 0\n",
        "cpu.stat": "usage_usec 1072942896478\nuser_usec 1\nsystem_usec 1\n"}
FREE = {**UNIT, "memory.high": "max\n", "memory.max": "max\n"}


def tree(root, units, own="srm-web.service"):
    (root / "proc/self").mkdir(parents=True)
    (root / "proc/self/cgroup").write_text(f"0::/{APP.removeprefix('sys/fs/cgroup/')}/{own}\n")
    for name, files in units.items():
        (root / APP / name).mkdir(parents=True)
        for f, text in files.items():
            (root / APP / name / f).write_text(text)
    (root / "proc/meminfo").write_text("MemTotal: 32057912 kB\nMemFree: 1 kB\nMemAvailable: 24449668 kB\n"
                                       "SwapTotal: 34603004 kB\nSwapFree: 29598088 kB\n")
    (root / "proc/loadavg").write_text("6.45 6.88 6.75 3/1081 2420275\n")
    (root / "proc/stat").write_text("cpu  1 2 3\ncpu0 1 2 3\ncpu1 1 2 3\nintr 5\n")


def test_own_unit_first_then_limited_siblings(tmp_path):
    tree(tmp_path, {"srm-web.service": UNIT, "bike-full.service": UNIT,
                    "claude-rc.service": FREE, "tmux-spawn-1.scope": FREE})
    units = read_units(tmp_path)
    assert [(u["name"], u["own"]) for u in units] == [("srm-web.service", True), ("bike-full.service", False)]
    b = units[1]
    assert (b["memory_high_bytes"], b["memory_max_bytes"]) == (20 * 2**30, 24 * 2**30)
    assert (b["soft_hits"], b["hard_hits"], b["oom_kills"], b["cpu_usage_usec"]) == (7297, 0, 0, 1072942896478)


def test_anon_and_file_split_from_memory_stat(tmp_path):
    tree(tmp_path, {"srm-web.service": UNIT})
    (u,) = read_units(tmp_path)
    assert (u["anon_bytes"], u["file_bytes"], u["memory_bytes"]) == (1932735283, 3950435533, 5883170816)


def test_max_and_missing_files_read_as_none(tmp_path):
    tree(tmp_path, {"srm-web.service": {k: v for k, v in FREE.items() if not k.startswith(("memory.peak", "memory.swap", "memory.stat"))}})
    (u,) = read_units(tmp_path)
    assert u["anon_bytes"] is None and u["file_bytes"] is None
    assert u["memory_high_bytes"] is None and u["memory_peak_bytes"] is None and u["swap_bytes"] is None


def test_unit_that_ended_is_skipped(tmp_path):
    tree(tmp_path, {"srm-web.service": UNIT, "gone.service": {"memory.high": "21474836480\n"}})
    assert [u["name"] for u in read_units(tmp_path)] == ["srm-web.service"]


def test_no_cgroup_v2_line_gives_no_units(tmp_path):
    (tmp_path / "proc/self").mkdir(parents=True)
    (tmp_path / "proc/self/cgroup").write_text("4:memory:/user.slice\n")
    assert read_units(tmp_path) == []


def test_machine(tmp_path):
    tree(tmp_path, {})
    m = read_machine(tmp_path)
    assert m["memory_available_bytes"] == 24449668 * 1024 and m["load_1m"] == 6.45 and m["cpus"] == 2


def test_disks_one_entry_per_filesystem(tmp_path):
    rows = read_disks({"map cache": tmp_path / "cache", "study cache": tmp_path / "cache-studies"},
                      {"study cache": 60 * 2**30})   # neither folder exists, both resolve to tmp_path
    assert len(rows) == 1 and rows[0]["labels"] == ["map cache", "study cache"]
    assert rows[0]["stop_bytes"] == 60 * 2**30 and 0 <= rows[0]["free_bytes"] <= rows[0]["total_bytes"]


def test_monitor_route_reads_files_only(tmp_path, monkeypatch):
    tree(tmp_path / "root", {"srm-web.service": UNIT})
    monkeypatch.setattr("srmweb.monitor.ROOT", tmp_path / "root")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: pytest.fail("the monitor started a process"))
    s = Settings("127.0.0.1", 8000, tmp_path / "a.db", tmp_path / "cache", 1, None, 10, tmp_path)
    with TestClient(create_app(s)) as client:
        body = client.get("/api/monitor").json()
    assert [lane["lane"] for lane in body["lanes"]] == ["main", "quick", "study"]
    assert body["units"][0]["own"] is True and body["machine"]["cpus"] == 2


def test_unreadable_disk_path_is_skipped_and_route_answers(tmp_path, monkeypatch):
    import os
    real = os.stat

    def stat(p, *a, **k):
        if "locked" in str(p):
            raise PermissionError(13, "denied")
        return real(p, *a, **k)

    monkeypatch.setattr("os.stat", stat)
    rows = read_disks({"map cache": tmp_path / "locked" / "cache", "study cache": tmp_path}, {})
    assert [r["labels"] for r in rows] == [["study cache"]]
    tree(tmp_path / "root", {"srm-web.service": UNIT})
    monkeypatch.setattr("srmweb.monitor.ROOT", tmp_path / "root")
    s = Settings("127.0.0.1", 8000, tmp_path / "a.db", tmp_path / "locked" / "cache", 1, None, 10, tmp_path)
    with TestClient(create_app(s)) as client:
        assert client.get("/api/monitor").status_code == 200
