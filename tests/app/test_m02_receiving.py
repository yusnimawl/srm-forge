import numpy as np
import pytest

from examples.converter.m02 import drive as d
from examples.converter.m02.guard import capacity
from examples.converter.m02.plan import R63, TOTAL, WINDOWS, bins
from examples.converter.r57.offset import check_driver, compile_offsets


def test_frozen_motor_and_reference():
    w = d.read(d.OUT / "reference.json")
    assert w["motor"] == d.read(d.OUT.parent / "m01/manifest.json")["winding"]
    assert w["rpm"] == 14851.2 and w["loaded_v"] == 295
    np.testing.assert_allclose(
        np.array(w["gross_w"]) - sum(w[k] for k in ("drag_w", "cut_w", "iron_w")),
        w["shaft_adjusted_w"],
    )
    assert min(w["shaft_adjusted_w"]) == pytest.approx(30937.3138, abs=0.001)
    assert d.sha(d.OUT / "reference.json") == d.CFG["reference"]
    assert d.sha(d.OUT / "candidates.csv") == d.CFG["candidates"]
    assert d.sha(d.ROOT / "examples/converter/m02/plan.py") == d.CFG["plan_code"]


@pytest.mark.parametrize("dt", [50, 100])
def test_speed_reaches_angle_controller_torque_and_offsets(dt, tmp_path):
    original = d.windows.OMEGA
    with d.speed():
        t = d.end(2)
        assert d.refine.coordinate(t) == pytest.approx(t * 1e-9 * d.OMEGA, abs=1e-13)
        assert d.replay.RATE == d.refine.RATE == d.old.startup.RATE
        assert d.checks.OMEGA == d.windows.OMEGA == pytest.approx(1555.213, abs=0.1)
        cfg = d.CASE.vector(dt)
        assert set(np.flatnonzero(cfg != R63.vector(dt))) == {14, 15, 17}
        ns = np.arange(0, t, dt)
        g = d.control.recorded(
            d.old.compile_bridge(tmp_path), dt, np.zeros((len(ns), 4))
        )
        duty = np.where(d.control.enabled(ns), 1.0, -1.0)
        v = np.where(g == 3, 293.0, -297.0)
        assert len(check_driver(compile_offsets(tmp_path), dt, duty, g, v)) == 4
        for n, p, _ in d.control.expected(dt, duty, np.zeros_like(duty)):
            assert 0 <= p < 4 and n >= 0
        assert np.array_equal(g[600 // dt], [0, 3, 3, 0])
    assert d.windows.OMEGA == original and d.control.CASE.rpm == 18961.8


def test_exact_clock_and_budget():
    a, b, c = WINDOWS
    assert bins(a, b) == bins(b, c) == 20
    assert bins(90, 126) < 20
    capacity(TOTAL - 100, 100)
    for args in ((0, 8501), (TOTAL - 1, 2), (-1, 1)):
        with pytest.raises(ValueError):
            capacity(*args)


def test_chunk_keeps_full_gate_history_and_detects_corruption(tmp_path):
    t = {
        "ns": np.array([50, 100, 150, 200]),
        "expected": np.array([[50, 1, 3], [150, 2, 0]]),
        "prior_gates": np.zeros(4),
    }
    meta = d.save_chunk(tmp_path, t, 50, 2, {"checks": {"energy": True}})
    actual = d.load_chunk(tmp_path, 50, {"ns": t["ns"][:2]}, meta)
    for k, value in t.items():
        np.testing.assert_array_equal(value, actual[k])
    (tmp_path / "50.npz").write_bytes(b"incomplete")
    with pytest.raises(ValueError, match="identity"):
        d.load_chunk(tmp_path, 50, None, meta)


def test_shared_interlock_does_not_self_deadlock(tmp_path):
    from examples.converter.m02.guard import extra_locks

    paths = [tmp_path / f"m01-r{n}" for n in (1, 2, 3, 4, 5, 57)]
    for p in paths:
        p.mkdir()
    assert extra_locks(tmp_path) == paths[4:]


@pytest.mark.parametrize("dt", [50, 100])
def test_segmented_pulse_uses_independent_counter_and_same_bridge(tmp_path, dt):
    from examples.converter.m02 import pulse
    from examples.converter.r60.edges import match, transitions

    with d.speed(), pulse.active():
        end = d.end(6)
        ns = np.arange(0, end, dt)
        x = d.control.enabled(ns)
        lib = pulse.compile_control(tmp_path)
        history = np.zeros(x.shape)
        g = pulse.recorded(lib, dt, history)
        actual = transitions(g, dt, 0)
        expected = pulse.expected(dt, x, history)
        errs, _ = match(actual, expected, dt)
        assert max(errs) <= dt + 1e-5 and len(actual) > 100
        v = np.choose(g, [-297.0, -2.0, 0.0, 293.0])
        assert len(check_driver(lib[1], dt, x, g, v)) == 4
        assert np.array_equal(g[600 // dt], [0, 3, 3, 0])
        k = 1 + np.flatnonzero((x[:-1, 0] == 0) & (x[1:, 0] == 1))[0]
        history[k - 2 : k + 8, 0] = 149.5
        assert np.array_equal(g, pulse.recorded(lib, dt, history))
        assert d.control.command(x[k - 1], history[k - 1], x[k - 2])[0] == 0
        assert d.control.command(x[k], history[k], x[k - 1])[0] == 1
        j = np.flatnonzero(x[:, 0] == 1)[4]
        history[j : j + 7, 0] = [150.0, 149.5, 149.6, 149.9, 150.0, 150.0, 149.0]
        prior = x[j - 1]
        for k in range(j, j + 7):
            prior = d.control.command(x[k], history[k], prior)
            x[k] = prior
        trip = pulse.recorded(lib, dt, history)
        assert not np.array_equal(g, trip)
        assert (
            len(
                check_driver(
                    lib[1], dt, x, trip, np.choose(trip, [-297.0, -2.0, 0.0, 293.0])
                )
            )
            == 4
        )
        with pytest.raises(ValueError, match="unscheduled"):
            pulse.expected(dt, x, history)


def test_ordered_restart_preserves_every_sample(tmp_path):
    with d.speed():
        stop = 0
        for j in (2, 4, 6):
            folder = tmp_path / f"shaped-{j:03}"
            folder.mkdir()
            ns = np.arange(50, d.end(j) + 50, 50)
            meta = d.save_chunk(
                folder,
                {
                    "ns": ns,
                    "amps": ns[:, None] * 2,
                    "expected": np.array([j]),
                    "prior_gates": np.zeros(4),
                },
                50,
                stop // 50,
                {"checks": {"energy": True}},
            )
            stop = d.end(j)
            manifest = {"50": meta, "plan": d.sha(d.pulse.FILE), "stop": stop}
            d.persist(folder / "completed.json", manifest)
        t = d.history(6, 50, tmp_path)
        np.testing.assert_array_equal(t["amps"][:, 0], ns * 2)
        assert t["expected"].tolist() == [6]
        d.persist(folder / "completed.json", {**manifest, "plan": "changed"})
        with pytest.raises(ValueError, match="history"):
            d.history(6, 50, tmp_path)


@pytest.mark.parametrize("dt", [50, 100])
def test_phase_trim_uses_supervisor_tick_and_preserves_start(dt, tmp_path):
    from examples.converter.m02 import pulse

    with d.speed(), pulse.active():
        assert (pulse.CHANGE - d.CASE.ctrl_phase) % 50000 == 0
        assert d.end(38) < pulse.CHANGE < d.end(39)
        ns = np.arange(0, d.end(40), dt)
        cmd = d.control.enabled(ns)
        lib = pulse.compile_control(tmp_path)
        amps = np.zeros_like(cmd)
        g = pulse.recorded(lib, dt, amps)
        old = np.stack([lib[2][0]] * 2)
        base = pulse.requested(ns, old)
        assert np.array_equal(base[ns <= pulse.CHANGE], cmd[ns <= pulse.CHANGE])
        assert np.array_equal(cmd[:, :2], base[:, :2])
        assert (cmd[:, 2:].sum(axis=0) < base[:, 2:].sum(axis=0)).all()
        assert (
            len(
                check_driver(
                    lib[1], dt, cmd, g, np.choose(g, [-297.0, -2.0, 0.0, 293.0])
                )
            )
            == 4
        )


def test_extinction_bisects_only_coarse_falling_intervals():
    i = np.array(
        [[0, 0, 1, 1], [2, 2, 1, 1], [0, 0, 1, 1], [0, 0, 0, 1], [0, 0, 2, 0]], float
    )
    assert d.extinction.cuts(np.array([0, 10000, 20000, 25000, 31000]), i).tolist() == [
        1,
        3,
    ]


def test_ledger_checks_drift_on_both_grids():
    from examples.converter.m02.check import convergence

    def block(c):
        z = {
            "phase": {"peak_a": [130], "rms_a": [80]},
            "devices": {},
            "powers_w": {"converted_torque": c, "converted_flux": c},
            "checks": {"energy": True},
            "closure_w": {"total": 0.1},
            "gates": {"max_delay_ns": 98.0},
        }
        return {
            "fine": z,
            "coarse": z,
            "difference": {"peak_a": 0, "rms_a": 0, "conversion_span_w": 0},
        }

    a = block(31000)
    assert len(convergence([a, block(31050)])) == 4
    with pytest.raises(ValueError, match="drift"):
        convergence([a, block(31051)])
    a["coarse"]["closure_w"]["total"] = 5.1
    with pytest.raises(ValueError, match="energy"):
        convergence([a, block(31000)])


def test_gates_preserve_strict_limits_and_paths():
    from examples.converter.m02.report import devices, eligible

    base = [30001, 7, 19999, 170, 100, 20]
    assert eligible(*base)
    for j, bad in enumerate((30000, 7.0001, 20000, 170.01, 100.01, 20.01)):
        assert not eligible(*base[:j], bad, *base[j + 1 :])
    actual = devices(np.ones(3), np.array([0, 1, 3]))
    assert {k: v.tolist() for k, v in actual.items()} == {
        "U": [0, 0, 1],
        "L": [0, 1, 1],
        "D1": [1, 1, 0],
        "D2": [1, 0, 0],
    }


def test_public_m02_evidence_is_self_consistent():
    from examples.converter.m02.check import convergence
    from examples.converter.m02.report import rows

    path = d.OUT
    manifest = d.read(path / "manifest.json")
    for root, key in [(path, "artifacts"), (d.ROOT, "code")]:
        assert all(
            d.sha(root / file) == digest for file, digest in manifest[key].items()
        )
    decision = d.read(path / "decision.json")
    settled = d.read(path / "settled.json")["windows"]
    assert len(convergence(settled)) == 4
    data = rows(path / "ledger.csv")
    assert len(data) == 8
    for row in data:
        w = settled[[150, 210].index(int(row["through"]))][
            "fine" if row["step"] == "50" else "coarse"
        ]
        p = w["powers_w"]
        assert float(row["adjusted_w"]) == pytest.approx(
            p["net_input"]
            - p["device"]
            - p["copper"]
            - p["stored_change"]
            - sum(float(row[k]) for k in ["iron_w", "laser_w", "drag_w"]),
            abs=0.005,
        )
        assert row["outside_fit"] == "True"
    assert decision["minimum_w"] == pytest.approx(
        min(float(r["adjusted_w"]) for r in data)
    )
    assert decision["conditional_pass"] and decision["physical_acceptance"] == "open"
    checks = rows(path / "extrema.csv")
    assert len(checks) == len(d.read(path / "freeze.json")) == 140
    assert all(r["verdict"] == "pass" for r in checks)
    assert len(rows(path / "archive.csv")) == 111
    assert sum(float(r["seconds"]) for r in rows(path / "cost.csv")) == pytest.approx(
        manifest["charged_s"]
    )
    assert manifest["charged_s"] <= TOTAL


def test_published_trend_separates_grid_errors_from_measured_peaks():
    from examples.converter.m02.report import rows

    t = rows(d.OUT / "trend.csv")
    pilot = d.read(d.OUT / "pilot.json")["two_pitch_means"]
    for row, expected in zip(t[:3], pilot, strict=True):
        assert float(row["peak_a"]) == pytest.approx(expected["phase_peak_a"])
        assert float(row["grid_peak_a"]) == pytest.approx(expected["peak_a"])
    assert max(float(q["peak_a"]) for q in t) == pytest.approx(
        d.read(d.OUT / "decision.json")["history_peak_a"]
    )
    assert all(
        0 <= float(q["grid_rms_a"]) <= 0.5 and 0 <= float(q["grid_peak_a"]) <= 1
        for q in t
    )
