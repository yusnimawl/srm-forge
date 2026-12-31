import numpy as np
import pytest

from examples.converter.r44.plan import prefix as from_start
from examples.converter.r48 import run
from examples.converter.r48.plan import ENDS, PITCH, STOP


def test_end_and_scope():
    assert ENDS[-1] == STOP and 0 <= STOP - 68 * PITCH < 50000
    assert all((x - 25000) % 50000 == 0 for x in ENDS)
    with pytest.raises(ValueError, match="no test dispatch"):
        run.authorize({}, None)


def test_saved_feedback_restart(tmp_path):
    lib = run.bridge(tmp_path)
    prior = run.read(run.BASE / "m01-r40/result-50.json")
    state, duty, z = from_start(lib)
    first = run.schedule(lib, duty, state["end"])
    s, u, integ, _ = run.prefix(prior, 50, lib)
    assert first == run.schedule(lib, u, s["ns"])
    np.testing.assert_array_equal(z, integ)
    assert state["amps"] == s["amps"] and state["psi"] == s["flux"]
    prior["effective"].append([s["ns"] - 50, 1, 0])
    with pytest.raises(ValueError, match="history"):
        run.prefix(prior, 50, lib)


def test_frozen_coverage_and_recovery(tmp_path):
    rows = [r for r, _ in run.placed()]
    prior = run.read(run.BASE / "m01-r40/result-50.json")
    m = run.chart(run.startup(), np.array(prior["snapshots"][-1]["amps"]), rows)
    checks = run.freeze(m)
    assert len(checks) == 152
    assert max(np.linalg.norm(q["amps"] - m.u(q["theta"])) for q in checks) <= 0.451
    r = run.cell(tmp_path, "probe", checks[0], lambda: checks[1])
    assert run.cell(tmp_path, "probe", checks[0], lambda: pytest.fail("repeat")) == r
    with pytest.raises(ValueError, match="drift"):
        run.cell(tmp_path, "probe", checks[2], lambda: None)
    with pytest.raises(RuntimeError):
        run.cell(tmp_path, "failed", {}, lambda: (_ for _ in ()).throw(RuntimeError()))
    with pytest.raises(ValueError, match="reservation"):
        run.cell(tmp_path, "failed", {}, lambda: None)


@pytest.mark.parametrize("ns", [50, 100, 200])
def test_three_grid_crest_check_against_compiled_converter(tmp_path, ns):
    from examples.converter.r48.replay import compare, expected, step

    lib = run.bridge(tmp_path)
    lib.init(ns * 1e-9, 0)
    u = np.array([-1.0, -1.0, 0.6996762835835412, 1.0])
    prior = np.array([0, 0, 3, 3])
    t0 = 1725000
    for t in range(t0 - 5000, t0, ns):
        g, _ = step(lib, t * 1e-9, u)
    np.testing.assert_array_equal(g, prior)
    ideal, _ = expected(u, t0, prior)
    events = []
    for t in range(t0, t0 + 50000, ns):
        g, _ = step(lib, t * 1e-9, u)
        for j in np.flatnonzero(g != prior):
            events.append((t, int(j), int(g[j])))
        prior = g
    assert len(ideal) == 2 and max(compare(events, ideal, ns)) <= ns
    with pytest.raises(ValueError, match="insufficient"):
        expected(np.full(4, 0.1), t0, prior)


@pytest.mark.parametrize("ns", [200, 100, 50])
def test_inertial_pulse_rejection(tmp_path, ns):
    from examples.converter.r48.replay import compare, expected, step

    lib = run.bridge(tmp_path)
    lib.init(ns * 1e-9, 0)
    for center, width in [(1800000, 343.0586409648), (2200000, 331.268358997)]:
        u = np.array([-1.0, -1.0, 1 - width / 50000, -1.0])
        t0 = center - 25000
        for t in range(t0 - 5000, t0, ns):
            prior, _ = step(lib, t * 1e-9, u)
        ideal, _ = expected(u, t0, prior)
        events = []
        for t in range(t0, t0 + 50000, ns):
            g, _ = step(lib, t * 1e-9, u)
            for j in np.flatnonzero(g != prior):
                events.append((t, int(j), int(g[j])))
            prior = g
        if ns == 200:
            assert not events and len(ideal) == 2
        else:
            assert len(events) == 2 and max(compare(events, ideal, ns)) <= ns


def test_monitor_closes_connections_and_keeps_queue_stop(tmp_path, monkeypatch):
    import sqlite3

    from examples.drive_lab.run_block_a import guard

    database = tmp_path / "jobs.db"
    writer = sqlite3.connect(database)
    writer.execute("CREATE TABLE jobs(status TEXT)")
    connect = sqlite3.connect
    handles = []

    def track(*a, **kw):
        handles.append(connect(*a, **kw))
        return handles[-1]

    monkeypatch.setattr(sqlite3, "connect", track)
    clock = iter(range(50))
    stop = guard(tmp_path, 0, database, clock=lambda: next(clock), free=lambda: 1e11)
    try:
        for _ in range(4):
            assert not stop()
        writer.execute("INSERT INTO jobs VALUES ('queued')")
        writer.commit()
        assert stop() and len(handles) == 5
        for connection in handles:
            with pytest.raises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")
    finally:
        writer.close()


def test_split_at_direct_field_knot_preserves_neighbors():
    from examples.converter.r48.refine import anchor, patch

    rows = [r for r, _ in run.placed()]
    prior = run.read(run.BASE / "m01-r40/result-50.json")
    m = run.chart(run.startup(), np.array(prior["snapshots"][-1]["amps"]), rows)
    k = 5
    a, b = m.x[k : k + 2]
    key = anchor(m, k, rows)
    assert key["start"] == rows[k]["start"] and a < key["theta"] < b
    t = key["theta"]
    v = m.u(t)
    u = m.u(t, 1)
    r = {
        "theta": t,
        "amps": v,
        "mixed": m.p(t, 1) - m.H(t) @ u,
        "physical": {
            "h": m.H(t),
            "psi": m.p(t),
            "coenergy": m.w(t),
            "vw": m.w(t, 1) - m.p(t) @ u,
        },
    }
    outside = [f.c.copy() for f in (m.u, m.H, m.w, m.p)]
    patch(m, k, r)
    for c, f in zip(outside, (m.u, m.H, m.w, m.p), strict=True):
        np.testing.assert_array_equal(c[:, :k], f.c[:, :k])
        np.testing.assert_array_equal(c[:, k + 1 :], f.c[:, k + 2 :])
    assert len(run.freeze(m)) == 153
