"""The approved bike comparison covers only the 12:1 low-speed gate."""

import math

import pytest

from examples.drive_lab import block_a as gate


def test_block_a_rejects_an_unapproved_manifest_before_loading_any_model(tmp_path):
    (tmp_path / "manifest.json").write_text("{}")
    with pytest.raises(ValueError, match="manifest"):
        gate.inputs(tmp_path, tmp_path)


def test_same_speed_and_peak_at_both_loaded_voltages():
    from examples.drive_lab.refine import designs
    from srmapp.turns import ripple_volts

    case = designs("section-06")[0]
    for bus in [300, 355]:
        r = gate.at_bus(case, bus)
        assert r.design == case.design and r.winding == case.winding
        assert r.requirements.base_speed_rpm == 5304.0
        assert r.requirements.peak_torque_nm == pytest.approx(54.01185851535)
        assert r.requirements.bus_voltage_v == bus
        assert ripple_volts(r.requirements) == 420.0
        assert r.requirements.peak_torque_nm * 5304 * math.pi / 30 == pytest.approx(30000)
    with pytest.raises(ValueError):
        gate.at_bus(case, 420)


def test_fixed_seed_must_fit_and_snap_to_both_grids():
    gate.check_control(24.0, 56 + 1 / 3, 127.33, 127.33)
    for on, off, cap in [(23, 22, 120), (24, 56, 127.34), (23.1, 56, 100), (23, 56, float("nan"))]:
        with pytest.raises(ValueError):
            gate.check_control(on, off, cap, 127.33)


def test_no_partial_coupling_or_single_pass_with_bad_flux():
    from types import SimpleNamespace

    c = SimpleNamespace(unsettled=False, strength=1, last_change=0.001, flux_residual=0.009, passes=1)
    assert gate.qualified(c)
    for key, val in [("strength", 0.9), ("last_change", 0.005), ("flux_residual", 0.011), ("unsettled", True)]:
        assert not gate.qualified(SimpleNamespace(**{**vars(c), key: val}))


def test_voltage_uses_integrator_current_and_wraps_period():
    import numpy as np

    from examples.drive_lab.gate_check import voltages

    # Two steps of one second. R = 1, dpsi/dt = +5 then -5 V.
    psi = np.array([[0.0], [5.0]])
    amps = np.array([[1.0], [3.0]])
    applied, average = voltages(psi, amps, 1.0, 1.0, psi[0])
    np.testing.assert_allclose(applied[:, 0], [6, -2])
    np.testing.assert_allclose(average[:, 0], [7, -3])


def test_drive_gate_uses_shaft_and_both_flux_loops():
    from examples.drive_lab.gate_check import outcome

    assert outcome([30018, 30017, 30022], True, 30000) == "met"
    assert outcome([30018, 30017, 29999], True, 30000) == "unresolved"
    assert outcome([29990, 29970, 29950], True, 30000) == "miss"
    assert outcome([29990, 29970, 29930], True, 30000) == "unresolved"
    assert outcome([30001] * 3, False, 30000) == "unresolved"
    assert outcome([30060] * 3, True, 30000) == "met"
    assert outcome([30000, 30000, float("nan")], True, 30000) == "unresolved"


def test_iron_and_drag_subtracted_once_and_dc_only_on_input():
    from examples.drive_lab.gate_check import balance

    data = balance([18000, 17983, 17981], 100, 5, 2000)
    assert data["shaft_w"] == [17895, 17878, 17876]
    assert data["input_w"] == 20000 and data["total_loss_w"] == 2105


def test_highest_common_step_uses_the_lower_estimate_and_requires_both_cases():
    from examples.drive_lab.match import common_step

    a = {"gate": "miss", "shaft_w": [18118, 18100, 18104]}
    b = {"gate": "miss", "shaft_w": [18010, 17992, 17994]}
    assert common_step(a, b) == 17750
    assert common_step(a, a) == 18000
    with pytest.raises(ValueError):
        common_step(a, {**b, "gate": "unresolved"})


def test_predictor_rebases_all_phase_fluxes_only_when_the_cap_falls():
    import numpy as np

    from examples.drive_lab.match import rebase

    raw = {
        "currents": np.array([[127.0, 80.0]]),
        "psi": np.array([[0.250, 0.130]]),
        "l_inc": np.array([[[0.001, 0.0001], [0.0001, 0.0015]]]),
    }
    shifted = rebase(raw, 125)
    np.testing.assert_allclose(shifted["currents"], [[125.0, 80.0]])
    np.testing.assert_allclose(shifted["psi"], [[0.248, 0.1298]])
    np.testing.assert_allclose(rebase(raw, 127)["psi"], [[0.250, 0.130]])
    assert raw["currents"][0, 0] == 127.0


def test_flat_but_weak_torque_is_not_a_match_and_sample_count_cannot_change_error():
    import numpy as np

    from examples.drive_lab.gate_check import profile

    weak = profile([8, 8, 8, 8], 10)
    assert weak["rms_ac_nm"] == 0 and weak["mean_error_nm"] == -2
    assert weak["normalized_mse"] == pytest.approx(0.04)
    uneven = profile([8, 12], 10)
    assert uneven["mean_error_nm"] == 0 and uneven["rms_ac_nm"] == 2
    assert uneven["normalized_mse"] == pytest.approx(0.04)
    assert profile([9, 11] * 26, 10) == pytest.approx(profile([9, 11], 10))
    for samples, target in [([1, np.nan], 3), ([3, 3], 0), ([], 2), ([[1], [1]], 1)]:
        with pytest.raises(ValueError):
            profile(samples, target)


def test_rail_polarity_and_current_clamp_use_the_end_of_each_step():
    import numpy as np

    from examples.drive_lab.gate_check import converter
    from srmapp.drive.joint import LIMIT, VOLTAGE, ZERO

    # One phase at four sample points. Pulse covers steps 0 and 1.
    v = np.array([[300.0], [150.0], [-300.0], [0.0]])
    amps = np.array([[0.0], [70.0], [90.0], [0.0]])
    modes = np.array([[VOLTAGE], [LIMIT], [VOLTAGE], [ZERO]])
    ctrl = {"cap_a": 90, "on_deg": 0, "off_deg": 30}
    assert converter(v, amps, modes, ctrl, 300)["modes_ok"]
    assert not converter(-v, amps, modes, ctrl, 300)["modes_ok"]
    assert not converter(v, amps / 2, modes, ctrl, 300)["modes_ok"]
    assert not converter(v * 1.01, amps, modes, ctrl, 300)["modes_ok"]


def test_recover_both_frozen_cases_and_reject_a_missing_map_without_solving(tmp_path):
    from examples.drive_lab.run_block_a import restore_plan

    plan = tmp_path / "frozen"
    restore_plan(plan)
    assert len(list(plan.glob("*.case-inputs.json"))) == 2
    with pytest.raises(FileNotFoundError, match="map_4cff"):
        gate.inputs(plan, tmp_path)
    with pytest.raises(FileExistsError):
        restore_plan(plan)


def test_no_nan_or_overwrite_in_attempt_record(tmp_path):
    f = tmp_path / "result.json"
    with pytest.raises(ValueError):
        gate.write_record(f, {"power": math.nan})
    assert not f.exists()
    gate.write_record(f, {"power": 100})
    with pytest.raises(FileExistsError):
        gate.write_record(f, {"power": 200})
    assert "100" in f.read_text()


def test_limit_attempts_clock_and_server_activity_before_launch(tmp_path):
    import sqlite3

    from examples.drive_lab.run_block_a import guard, next_folder

    start = 1000
    db = tmp_path / "web.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE jobs (status TEXT)")
    pause = guard(tmp_path, start, db, clock=lambda: start + 2, temperature=lambda: 72, free=lambda: 100e9)
    assert not pause()
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO jobs VALUES ('queued')")
    assert guard(tmp_path, start, db, clock=lambda: start + 3, temperature=lambda: 72, free=lambda: 100e9)()
    assert guard(tmp_path, start, None, clock=lambda: start + 9000)()
    assert guard(tmp_path, start, None, clock=lambda: start + 2, free=lambda: 59e9)()
    for i in range(10):
        folder = next_folder(tmp_path)
        assert folder.name == f"attempt-{i + 1:02}"
        folder.mkdir()
    with pytest.raises(ValueError, match="attempt"):
        next_folder(tmp_path)


def test_guard_stops_on_sustained_heat(tmp_path):
    from examples.drive_lab.run_block_a import guard

    clock = iter([1.0, 11.0, 22.0])
    pause = guard(tmp_path, 0.0, None, clock=lambda: next(clock), temperature=lambda: 99, free=lambda: 100e9)
    assert not pause()
    assert not pause()
    assert pause()


def test_the_entire_match_interval_must_fit_and_clipped_controls_cannot_replace_the_peak():
    from examples.drive_lab.gate_check import in_window, outcome
    from examples.drive_lab.gate_view import select_gate, select_match

    assert outcome([18049, 18051, 18042], True, 18000) == "met"
    assert not in_window([18049, 18051, 18042], True, 18000)

    def row(limit, target, watts, loss):
        return {
            "key": "cut",
            "control": {"cap_a": limit, "target_w": target},
            "valid": True,
            "bus_v": 300,
            "shaft_w": [watts] * 3,
            "total_loss_w": loss,
        }

    rows = [
        row(115, 30000, 16400, 2800),
        row(127, 30000, 17900, 3100),
        row(125, 17750, 17770, 2950),
        row(123, 17750, 17730, 2700),
        row(125, 17750, 17780, 2850),
    ]
    assert select_gate(rows, "cut", 300, 127) is rows[1]
    assert select_match(rows, "cut", 300, 17750) is rows[4]
    assert select_match(rows, "cut", 355, 17750) is None
    assert select_gate(rows, "section-06", 300, 127) is None


def test_true_last_flux_removes_periodic_closure_error_without_clipping_real_overvoltage():
    import numpy as np

    from examples.drive_lab.gate_check import voltages

    # A tiny closure residual becomes an apparent 0.01 V overshoot at this step size.
    flux = np.array([[0.0], [0.0030001]])
    end = np.array([0.0000001])
    actual, _ = voltages(flux, np.zeros_like(flux), 0.0, 1.0e-5, end)
    np.testing.assert_allclose(actual[:, 0], [300.01, -300.0])


def test_publish_only_complete_pairs_preserves_the_previous_study_and_detects_tampering(tmp_path):
    import json

    from examples.drive_lab.gate_view import attach
    from examples.drive_lab.run_block_a import EVIDENCE

    manifest = json.loads((EVIDENCE / "manifest.json").read_text())
    dst = tmp_path / "study.json"
    old = {"state": "finished", "sections": [], "drive_only": [], "samples": 24}
    dst.write_text(json.dumps(old))
    result = {"manifest_sha256": gate.MANIFEST, "attempts": []}
    for bus in gate.BUSES:
        for key in gate.KEYS:
            spec = manifest["cases"][key]
            for target, watts in [(30000, 17950), (17750, 17774)]:
                dense = {"loop_w": watts + 102, "valid": True, "device_a": 169, "max_j_a_mm2": 13, "dc_w": 2700}
                result["attempts"].append(
                    {
                        "key": key,
                        "bus_v": bus,
                        "rpm": 5304,
                        "reference_hash": spec["reference_design_hash"],
                        "control": {"target_w": target, "cap_a": spec["current_ceiling_a"]},
                        "gate": "miss",
                        "valid": True,
                        "settled": True,
                        "steps_360": dense,
                        "steps_720": dense,
                        "torque_nm": [(watts + 102) / gate.OMEGA] * 52,
                        "shaft_w": [watts] * 3,
                        "ripple": 0,
                        "regions_w": {"stator_pole": 100},
                        "mechanical_w": 2,
                        "total_loss_w": 2802,
                    }
                )
    attach(dst, result)
    data = json.loads(dst.read_bytes())
    assert [(r["bus_v"], r["target_w"]) for r in data["bike_gate"]] == [
        (300, 30000),
        (300, 17750),
        (355, 30000),
        (355, 17750),
    ]
    assert [pair["matched"] for pair in data["bike_gate"]] == [False, True, False, True]
    assert all(data[k] == v for k, v in old.items())
    result["attempts"].pop()
    attach(dst, result)
    before = dst.read_bytes()
    assert len(json.loads(before)["bike_gate"]) == 3
    result["attempts"][-1]["torque_nm"][0] = 0
    with pytest.raises(ValueError, match="balance"):
        attach(dst, result)
    assert dst.read_bytes() == before


def test_interrupted_attempt_consumes_budget_but_never_fabricates_power(tmp_path):
    from examples.drive_lab.run_block_a import collect, next_folder

    (tmp_path / "attempt-01-checked.npz").touch()
    assert next_folder(tmp_path).name == "attempt-01"
    f = next_folder(tmp_path)
    f.mkdir()
    request = {"key": "cut", "bus": 300, "control": {"target_w": 17750}}
    gate.write_record(f / "request.json", request)
    with pytest.raises(FileNotFoundError):
        collect({}, tmp_path)
    gate.write_record(f / "interrupted.json", {"reason": "interrupted", "finished": False})
    result = collect({}, tmp_path)
    assert result["attempts"] == []
    assert result["incomplete"] == [{"attempt": "attempt-01", "request": request, "reason": "interrupted"}]
    assert next_folder(tmp_path).name == "attempt-02"
    gate.write_record(f / "loss.json", {})
    with pytest.raises(ValueError):
        collect({}, tmp_path)


def test_published_strokes_reconcile_with_their_own_samples_and_commands():
    import csv
    import json
    from collections import defaultdict

    import numpy as np

    from examples.drive_lab.gate_view import pairs
    from examples.drive_lab.run_block_a import EVIDENCE, MAX_ATTEMPTS

    report = json.loads((EVIDENCE / "results.json").read_bytes())
    controls = json.loads((EVIDENCE / "controls.json").read_bytes())
    spec = json.loads(gate.checked(EVIDENCE / "manifest.json", gate.MANIFEST))
    samples = defaultdict(list)
    with (EVIDENCE / "samples.csv").open() as stream:
        for record in csv.DictReader(stream):
            samples[record["attempt"]].append(record)

    assert len(controls) + len(report["incomplete"]) <= MAX_ATTEMPTS
    assert set(samples) == {r["attempt"] for r in report["attempts"]}
    for request, row in zip(controls, report["attempts"], strict=True):
        assert request == {"bus": row["bus_v"], "key": row["key"], "control": row["control"]}
        case = spec["cases"][row["key"]]
        raw = samples[row["attempt"]]
        assert len(raw) == 52
        assert row["reference_hash"] == case["reference_design_hash"]
        torque = np.array([float(r["torque_nm"]) for r in raw])
        angles = np.array([float(r["angle_rad"]) for r in raw])
        amps = np.array([[float(r[f"i_{p}_a"]) for p in "ABCD"] for r in raw])
        np.testing.assert_allclose(angles, np.arange(52) * math.pi / 156, atol=1e-12)
        np.testing.assert_array_equal(torque, row["torque_nm"])
        np.testing.assert_allclose(np.sqrt(np.mean(amps**2, axis=0)), row["sampled"]["rms_a"])
        assert amps.max() <= row["control"]["cap_a"] + 1e-7
        drag = sum(row["regions_w"].values()) + row["mechanical_w"]
        assert row["shaft_w"][0] == pytest.approx(torque.mean() * 5304 * math.pi / 30 - drag)
        for j, steps in enumerate((360, 720), 1):
            dense = row[f"steps_{steps}"]
            assert dense["valid"] and dense["periodic"] and not dense["beyond"]
            assert dense["max_applied_v"] <= row["bus_v"] + 1e-5
            assert dense["device_a"] <= 170 and dense["max_j_a_mm2"] <= 20
            assert row["shaft_w"][j] == pytest.approx(dense["loop_w"] - drag)
            assert dense["dc_w"] == pytest.approx(sum(a * a for a in dense["rms_a"]) * case["resistance_ohm"])
        assert row["total_loss_w"] == pytest.approx(drag + row["steps_720"]["dc_w"])
    assert {p["bus_v"] for p in pairs(report) if p["target_w"] == 30000} == {300, 355}


def test_two_successful_30kw_requests_do_not_establish_equal_output():
    from examples.drive_lab.gate_check import matched_pair, outcome

    def point(watts):
        return {"shaft_w": [watts] * 3, "valid": True}

    assert outcome([30120] * 3, True, 30000) == "met"
    assert outcome([30300] * 3, True, 30000) == "met"
    assert not matched_pair(point(30120), point(30300), 30000)
    assert not matched_pair(point(30120), point(30121), 30000)
    assert matched_pair(point(30000), point(30050), 30000)
    assert not matched_pair(point(30000), point(30050.01), 30000)
    assert not matched_pair(point(29999), point(30001), 30000)
    assert not matched_pair(point(30000), {"shaft_w": [30010, 29999, 30008], "valid": True}, 30000)


@pytest.mark.parametrize("partial", [None, b'{"gate":', b"{}"])
def test_restart_audit_after_dense_was_written(tmp_path, monkeypatch, partial):
    import json

    import numpy as np

    from examples.drive_lab import run_block_a as runner

    # Use the first saved request and its checked row. Only the two derived files may change.
    request = json.loads((runner.EVIDENCE / "controls.json").read_bytes())[0]
    saved = json.loads((runner.EVIDENCE / "results.json").read_bytes())["attempts"][0]
    folder = tmp_path / saved["attempt"]
    folder.mkdir()
    gate.write_record(folder / "request.json", request)
    raw = {"field.json": b"field", "field.npz": b"raw", "loss.json": b"loss"}
    for name, data in raw.items():
        (folder / name).write_bytes(data)
    dense, audit = folder / "dense.npz", folder / "audit.json"
    np.savez_compressed(dense, stale=[0])
    if partial is not None:
        audit.write_bytes(partial)
    expected = {k: v for k, v in saved.items() if k not in ("key", "attempt")}
    arrays = {"torque": np.array(saved["torque_nm"])}
    monkeypatch.setattr(runner, "evaluate", lambda model, path: (expected, arrays))
    monkeypatch.setattr(runner, "run_point", lambda *args, **kwargs: pytest.fail("unexpected field solve"))
    models = {(request["key"], request["bus"]): object()}
    assert runner.audit(models, folder) == saved
    assert json.loads(audit.read_bytes()) == expected
    with np.load(dense, allow_pickle=False) as data:
        assert data.files == ["torque"]
        np.testing.assert_array_equal(data["torque"], arrays["torque"])
    before = {p.name: p.stat().st_mtime_ns for p in folder.iterdir()}
    assert runner.audit(models, folder) == saved
    assert before == {p.name: p.stat().st_mtime_ns for p in folder.iterdir()}
    assert all((folder / k).read_bytes() == v for k, v in raw.items())


def test_publish_full_current_and_separate_30kw_loss_pair():
    import json
    from copy import deepcopy

    from examples.drive_lab.gate_view import pairs
    from examples.drive_lab.run_block_a import EVIDENCE

    saved = json.loads((EVIDENCE / "results.json").read_bytes())
    baseline = pairs(saved)
    assert [(p["target_w"], p["matched"]) for p in baseline] == [
        (30000, False),
        (17750, True),
        (30000, False),
        (18000, True),
    ]
    # Synthetic passing fixtures. Shift the torque and both loop estimates together.
    for bus in gate.BUSES:
        simulated = deepcopy(saved)
        for row in list(simulated["attempts"]):
            if row["bus_v"] != bus or row["gate"] != "miss" or row["control"]["target_w"] != 30000:
                continue
            watts = 30120 if row["key"] == "section-06" else 30300
            row["gate"] = "met"
            for stroke, power in [(row, watts), (deepcopy(row), 30020 if watts == 30120 else 30040)]:
                if stroke is not row:
                    stroke["control"]["cap_a"] -= 2
                    simulated["attempts"].append(stroke)
                em = power + stroke["iron_w"] + stroke["mechanical_w"]
                stroke["shaft_w"] = [power] * 3
                stroke["torque_nm"] = [em / gate.OMEGA] * 52
                for n in (360, 720):
                    stroke[f"steps_{n}"]["loop_w"] = em
        published = pairs(simulated)
        a, b = [p for p in published if p["bus_v"] == bus]
        assert a["target_w"] == b["target_w"] == 30000
        assert not a["matched"] and b["matched"]
        assert [a[k]["shaft_w"] for k in ("open_slot", "field_cut")] == pytest.approx([30120, 30300])
        assert [b[k]["shaft_w"] for k in ("open_slot", "field_cut")] == pytest.approx([30020, 30040])
        assert [r for r in published if r["bus_v"] != bus] == [r for r in baseline if r["bus_v"] != bus]


def test_retry_between_derived_file_replacements(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    import numpy as np

    from examples.drive_lab import run_block_a as runner

    request = {"key": "cut", "bus": 300, "control": {"target_w": 17750}}
    gate.write_record(tmp_path / "request.json", request)
    row = {"control": request["control"], "valid": True}
    monkeypatch.setattr(runner, "evaluate", lambda *args: (row, {"a": np.arange(3)}))
    models = {("cut", 300): object()}
    replace = Path.replace

    def interrupt(source, dest):
        if dest.name == "audit.json":
            raise OSError("interrupted publication")
        return replace(source, dest)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupt)
        with pytest.raises(OSError, match="interrupted publication"):
            runner.audit(models, tmp_path)
    assert (tmp_path / "dense.npz").exists()
    assert not (tmp_path / "audit.json").exists()
    runner.audit(models, tmp_path)
    assert json.loads((tmp_path / "audit.json").read_bytes()) == row
