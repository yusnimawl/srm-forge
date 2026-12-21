"""Checks for the separate four-phase drive and mesh experiment."""

import json
import math
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest

from examples.drive_lab import refine
from examples.drive_lab.sensitivity import audit_torque
from srmapp.stack import RATED_ALLOWANCE
from srmcore.maps.identity import design_hash
from srmcore.mesh.settings import resolve_mesh_settings


@pytest.mark.parametrize("key,holes", [("section-06", (0, 0)), ("cut", (8, 6))])
def test_refinement_keeps_iron_and_exact_angle_grid(key, holes):
    _, ref, old, w = refine.designs(key)
    assert ref.machine == old.machine and ref.mesh.preset == "full"
    assert w.turns == 59 and w.paths == 2
    iron = ref.machine.iron
    assert (len(iron.stator_holes), len(iron.rotor_holes)) == holes
    assert design_hash(ref) != design_hash(old)
    for d in [ref, old]:
        mesh = NS(settings=resolve_mesh_settings(d.machine, d.mesh))
        actual = refine.common_angles(mesh, d.machine)
        assert np.allclose(actual, np.arange(52) * math.pi / (3 * 52), rtol=0, atol=1e-14)


def test_bad_band_cannot_silently_round_to_nearby_angles():
    mesh = NS(settings=NS(band_divisions=1320))
    with pytest.raises(ValueError, match="exactly"):
        refine.common_angles(mesh, NS(n_rotor_poles=6))


def test_quadrature_phase_and_mesh_change_are_distinct():
    # 1 rad/s. A constant mesh offset and an alternating torque component.
    result = audit_torque(30 / math.pi, [9, 11, 9, 11], [9, 13, 9, 13])
    assert result["full_kw"] == pytest.approx(0.011)
    assert result["mesh_delta_w"] == pytest.approx(1.0)
    assert result["half_grid_shift_w"] == pytest.approx(2.0)
    assert result["half_grid_kw"] == pytest.approx([0.009, 0.013])
    for bad in ([1.0, 2.0], [1.0, 2.0, np.nan, 4.0], [[1.0, 2.0], [3.0, 4.0]]):
        with pytest.raises(ValueError):
            audit_torque(100.0, bad, [1.0, 2.0, 3.0, 4.0])


@pytest.mark.parametrize(
    "fault", ["speed", "residual", "clipped", "device", "rms", "nan", "partial", "unsettled"]
)
def test_deny_unqualified_drive_strokes(fault):
    s = NS(
        rpm=1234.0,
        required_nm=5.0,
        strength=1.0,
        unsettled=False,
        last_change=0.001,
        passes=4,
        flux_residual=0.001,
        loss_torque_nm=5.0 * RATED_ALLOWANCE,
        torque_coupled_nm=4.7,
    )

    def check(valid=True, peak=169.0, density=1.95e7):
        return refine.qualify(s, NS(phase_current_a=170.0), 1234.0, 5.0, peak, density, 2e7, valid)

    assert check() is None
    if fault == "speed":
        s.rpm = 1324.0
    if fault == "residual":
        s.flux_residual = 0.011
    if fault == "partial":
        s.strength = 0.5
    if fault == "nan":
        s.torque_coupled_nm = np.nan
    if fault == "unsettled":
        s.unsettled = True
    assert check(
        fault != "clipped", 171.0 if fault == "device" else 169.0, 2.01e7 if fault == "rms" else 1.95e7
    )


def test_same_control_power_threshold_uses_weakest_power_check():
    row = {
        "reason": None,
        "double_steps_valid": True,
        "em_kw": 34.0,
        "loop_kw": 33.7,
        "double_steps_loop_kw": 33.59,
    }
    assert refine.screening_interval(row) == {"covered_kw": 29.75, "next_kw": 30.0}
    assert refine.screening_interval(dict(row, reason="current limit")) is None
    assert refine.screening_interval(dict(row, double_steps_valid=False)) is None


def test_rejected_limit_cannot_masquerade_as_a_success(monkeypatch):
    def rejected(*args):
        return {"reason": "unsettled", "map_fraction": args[-1]}, None, None

    monkeypatch.setattr(refine, "trial", rejected)
    run = refine.point_check(None, None, None, None, None, 1)
    assert run["selected"] is None
    assert [a["map_fraction"] for a in run["rejected"]] == [1.0, 0.98, 0.95, 0.90]


def test_refinement_never_replaces_existing_report_or_publishes_bad_data(monkeypatch, tmp_path):
    output = tmp_path / "report.json"
    argv = ["refine", "--cache", str(tmp_path / "cache"), "--output", str(output)]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit):
        refine.main()
    argv.append("--solve")
    monkeypatch.setattr(refine, "run", lambda *args: {"cases": [{}, {"kw": float("nan")}]})
    with pytest.raises(ValueError):
        refine.main()
    assert not output.exists()
    monkeypatch.setattr(refine, "run", lambda *args: {"cases": []})
    refine.main()
    with pytest.raises(SystemExit):
        refine.main()
    assert json.loads(output.read_bytes()) == {"cases": []}


def test_dense_drive_limits_include_ripple_clipping_and_all_phases(monkeypatch):
    monkeypatch.setattr(refine, "ripple_half", lambda *args: (43.0, None))
    w = NS(current=128.0, paths=2, copper_area=3e-6)
    trace = NS(current=np.zeros((720, 4)), valid=True, beyond=False)

    def accepted():
        return refine.trace_limits(trace, None, None, w, NS(phase_current_a=170.0), 20e6)

    trace.current[120, 2] = 127.0
    assert accepted()
    trace.current[460, 3] = 127.2
    assert not accepted()
    trace.current[:, 3] = 122.0
    assert not accepted()
    trace.current[:, 3] = 0.0
    trace.beyond = True
    assert not accepted()
    trace.beyond = False
    trace.current[5, 1] = np.nan
    assert not accepted()


def test_angle_probes_cannot_promote_invalid_control_or_replace_baseline():
    def proxy(on, off):
        return NS(torque_loop=10 + on + off, valid=off <= 0)

    rows = refine.neighbours(2.0, proxy, lambda t: t.valid, 20.0)
    offsets = {(r["on_offset_deg"], r["off_offset_deg"]) for r in rows}
    assert len(offsets) == 8 and (0.0, 0.0) not in offsets
    gains = [r["predicted_change_w"] for r in rows]
    assert gains.count(None) == 3
    assert max(g for g in gains if g is not None) == 1000.0


def test_bad_geometry_never_reaches_map(monkeypatch):
    monkeypatch.setattr(refine, "frozen_windows", lambda iron: iron)
    with pytest.raises(ValueError, match="recorded section"):
        refine.designs("cut")


def test_refined_evidence_closes_power_and_current_budgets():
    data = json.loads(refine.SOURCE.with_name("refinement.json").read_text())
    assert data["allowance"] == RATED_ALLOWANCE
    assert set(data["cases"]) == {"section-06", "cut"}
    for key, case in data["cases"].items():
        screen = case["map"]
        assert screen["design_hash"] == design_hash(refine.designs(key)[1])
        assert screen["filled"] == 0
        assert np.allclose(case["angles_rad"], np.arange(52) * math.pi / (3 * 52), rtol=0, atol=1e-14)
        assert len(case["points"]) == 2
        for point, request in zip(case["points"], screen["points"], strict=True):
            s = point["selected"]
            assert s["rpm"] == request["rpm"]
            assert s["strength"] == 1 and not s["beyond"] and s["double_steps_valid"]
            assert s["reason"] is None and s["peak_with_ripple_a"] <= 170
            currents = np.asarray(point["phase_currents_a"])
            assert currents.shape == (52, 4) and np.isfinite(currents).all()
            assert np.abs(currents).max() <= s["peak_a"] + 1e-8
            rms = np.sqrt(np.mean(currents**2, axis=0)).max()
            assert rms / (screen["winding"]["area_per_path_mm2"] * 2) <= s["j_rms_a_mm2"] + 1e-8
            assert s["j_rms_a_mm2"] <= 20
            power = np.mean(point["full_nm"]) * s["rpm"] * math.pi / 30000
            assert s["em_kw"] == pytest.approx(power)
            assert s["fixed_allowance_kw"] == pytest.approx(power - data["allowance"] * s["request_kw"])
            assert s["map_failed_kw"] > request["em_kw"] / (1 + data["allowance"])
            assert len(s["neighbours"]) == 8
            kw = min(power, s["loop_kw"], s["double_steps_loop_kw"]) / (1 + data["allowance"])
            assert point["allowance_grid"]["covered_kw"] <= kw < point["allowance_grid"]["next_kw"]
            loss = point["losses"]
            assert np.sum(currents**2) * screen["resistance_ohm"] / 52 == pytest.approx(loss["dc_w"])
            assert loss["nominal_shaft_kw"] == pytest.approx(
                power - (sum(loss["regions_w"].values()) + loss["mechanical_w"]) / 1000
            )
            check = audit_torque(s["rpm"], point["screening_nm"], point["full_nm"])
            assert point["sensitivity"]["mesh_delta_w"] == pytest.approx(check["mesh_delta_w"])


def test_view_publishes_saved_cut_without_adding_it_to_the_stack_sweep(tmp_path):
    from examples.drive_lab.maps import SOURCE
    from examples.drive_lab.view import attach
    from examples.shape_lab.screen import options
    from examples.shape_lab.study import SEEDS, load_section, prepare
    from srmweb.shape_report import ShapeReport

    path = tmp_path / "current.json"
    report = prepare(path, 24, [seed for seed in SEEDS if seed[0] == "Open slot"])
    (opened,) = report["sections"]
    source = json.loads(SOURCE.read_bytes())
    saved = next(s for s in source["sections"] if s["name"] == "Open slot")
    stacks = options(load_section(path, opened), saved, source["stacks_mm"], source["rms_cap_a_mm2"])
    opened.update(status="solved", options=stacks, waveform=saved["waveform"])
    report["state"] = "finished"
    path.write_text(json.dumps(report))
    original = path.read_bytes()
    files = {p.name: p.read_bytes() for p in tmp_path.glob("section-*")}
    evidence = json.loads(refine.SOURCE.with_name("refinement.json").read_bytes())
    cut_map = evidence["cases"]["cut"]["map"]
    correct = cut_map["design_hash"]
    cut_map["design_hash"] = evidence["cases"]["section-06"]["map"]["design_hash"]
    with pytest.raises(ValueError, match="geometry mismatch for Field cut"):
        attach(path, evidence)
    assert path.read_bytes() == original

    cut_map["design_hash"] = correct
    for _ in range(2):
        attach(path, evidence)
        shown = ShapeReport.model_validate_json(path.read_bytes())
        (sweep,) = shown.sections
        (cut,) = shown.drive_only
        assert (sweep.name, cut.name) == ("Open slot", "Field cut")
        assert [p.covered_kw for p in sweep.drive] == [30, 40]
        assert [p.covered_kw for p in cut.drive] == [29.5, 39.75]
        assert [p.mass_kg for p in cut.drive] == pytest.approx([9.341576] * 2)
        assert all(len(p.torque_nm) == 52 for p in cut.drive)
        (raw,) = json.loads(path.read_bytes())["sections"]
        raw.pop("drive")
        assert raw == opened
        assert {p.name: p.read_bytes() for p in tmp_path.glob("section-*")} == files


def test_view_joins_matching_drawings_only_and_stages_both_designs(tmp_path):
    from examples.drive_lab.view import SECTIONS, attach
    from examples.shape_lab.geometry import Shape
    from examples.shape_lab.study import store_section

    report = tmp_path / "current.json"
    shapes = []
    for index, (key, name) in enumerate(SECTIONS.items()):
        inputs = refine.designs(key)[0]
        item = store_section(report, index, name, Shape(), inputs.design.machine)
        item["status"] = "solved"
        shapes.append(item)
    before = json.dumps({"state": "finished", "sections": shapes})
    report.write_text(before)
    data = json.loads(refine.SOURCE.with_name("refinement.json").read_text())
    correct = data["cases"]["cut"]["map"]["design_hash"]
    data["cases"]["cut"]["map"]["design_hash"] = "other"
    with pytest.raises(ValueError, match="geometry mismatch"):
        attach(report, data)
    assert report.read_text() == before
    data["cases"]["cut"]["map"]["design_hash"] = correct
    cut = data["cases"]["cut"]
    cut["angles_rad"][0] = 1.0
    with pytest.raises(ValueError, match="pitch"):
        attach(report, data)
    cut["angles_rad"][0] = 0.0
    selected = cut["points"][0]["selected"]
    peak = selected["peak_with_ripple_a"]
    selected["peak_with_ripple_a"] = 171.0
    with pytest.raises(ValueError, match="limits"):
        attach(report, data)
    selected["peak_with_ripple_a"] = peak
    assert report.read_text() == before
    attach(report, data)
    shown = json.loads(report.read_text())
    assert not shown.get("drive_only")
    for s in shown["sections"]:
        assert len(s["drive"]) == 2
        assert len(s["drive"][0]["torque_nm"]) == 52
