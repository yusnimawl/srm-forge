"""Portable checks for the H phase replay. No field solver or private inputs."""

import math

import numpy as np
import pytest

from examples.capability.phase_audit import (
    align,
    classify,
    reframe,
    rms,
    signed_symmetry,
    validate_field,
    verify_relabel,
)


def test_uniform_delays_and_misindexed_trace():
    # A repeated nonconstant pulse gives the same RMS even when one start is wrong.
    pulse = np.maximum(np.sin(np.arange(52) * 2 * math.pi / 52), 0)
    amps = np.stack([np.roll(pulse, 13 * j) for j in range(4)], axis=1)
    assert np.max(np.ptp(align(amps), axis=1)) == 0
    assert np.allclose(rms(amps), rms(align(amps)))
    verify_relabel(amps, amps)
    wrong = amps.copy()
    wrong[:, 1] = np.roll(wrong[:, 1], 1)
    assert np.allclose(rms(amps), rms(wrong))
    with pytest.raises(ValueError, match="relabel"):
        verify_relabel(amps, wrong)


def test_reframe_indexes_both_inductance_axes():
    matrix = np.arange(52 * 16).reshape(52, 4, 4)
    shifted = reframe(matrix)
    assert shifted[51, 3, 2] == matrix[12, 0, 3]
    assert np.array_equal(matrix, reframe(shifted, inverse=True))
    with pytest.raises(ValueError):
        reframe(matrix[:-1])


def test_signed_rotation_requires_one_global_sign():
    assert signed_symmetry([1, -1, 1, -1, 1, -1, 1, -1])
    assert not signed_symmetry([1, -1, 1, -1, -1, 1, -1, 1])


def test_adjusted_gate_handles_mixed_or_invalid_points():
    assert classify([30003, 30004, 30005], True, 2) == "pass"
    assert classify([30003, 30004, 30005], True, 3) == "unresolved"
    assert classify([30003, 30004, 30005], True, 5) == "miss"
    assert classify([30001, 30051, 30052], True) == "unresolved"
    assert classify([30001, 30051, 30015], True) == "pass"
    assert classify([30001, 30002, 30003], False) == "unresolved"
    assert classify([30001, float("nan"), 30003], True) == "unresolved"


def test_reject_missing_samples_or_misindexed_inductance():
    raw = {
        "angles": np.arange(52) * math.pi / 156,
        "currents": np.zeros((52, 4)),
        "psi": np.zeros((52, 4)),
        "torque": np.ones(52),
        "l_inc": np.tile(np.eye(4), (52, 1, 1)),
    }
    validate_field(raw, 52)
    bad = dict(raw, angles=np.linspace(0, math.pi / 3, 52))
    with pytest.raises(ValueError, match="pitch"):
        validate_field(bad, 52)
    with pytest.raises(ValueError, match="reciprocity"):
        validate_field(dict(raw, l_inc=np.roll(raw["l_inc"], 1, axis=1)), 52)


def test_replay_symmetric_joint_model():
    from map_fixtures import synthetic_map

    from examples.capability.phase_audit import PITCH, replay
    from srmapp.drive.envelope import _tables
    from srmapp.drive.joint import map_l_inc, map_values

    table = _tables(synthetic_map(n_angles=24, psi_sat=0.04), PITCH, 20.0, 361)
    angles = np.arange(52) * PITCH / 52
    amps = np.zeros((52, 4))
    psi, _ = map_values(table, angles, amps)
    raw = {"angles": angles, "currents": amps, "psi": psi, "l_inc": map_l_inc(table, angles, amps)}
    r = {"bus": 100, "rpm": 6000, "resistance": 0.1, "control": {"on_deg": 15.0, "off_deg": 35.0}}
    normal = replay(table, raw, r, 1)
    rotated = replay(table, raw, r, 1, rotate=True)
    assert normal.valid and normal.current.max() > 0
    assert np.max(np.ptp(align(normal.current), axis=1)) < 1e-5
    verify_relabel(normal.current, rotated.current)


def test_portable_phase_evidence():
    """Verify the published balances without private mesh or waveform data."""
    import csv
    import json

    from examples.capability.phase_audit import DATA, ROAD, TOP

    root = DATA / "high-speed-phase"

    def read_csv(name):
        with (root / name).open(newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    r = json.loads((root / "result.json").read_bytes())
    assert r["rpm"] == TOP and r["bus"] == 295 and r["id"] == "H-7.0"
    assert r["cache"] == "ea488dbeb3f1dba52297e7e55d62f79de60e1dfeef85dd9688b244dac89fa893"
    motor = next(m for m in json.loads((DATA / "motors.json").read_bytes()) if m.get("id") == "H-7.0")
    phases = read_csv("phases.csv")
    powers = read_csv("power.csv")
    assert len(powers) == 6 and len(phases) == 72
    for case in powers:
        group = [
            x
            for x in phases
            if (x["rpm"], x["positions"]) == (case["rpm"], case["positions"]) and x["steps"] == "720"
        ]
        assert [x["phase"] for x in group] == list("ABCD")
        losses = [motor["resistance"] * float(x["rms_a"]) ** 2 for x in group]
        assert losses == pytest.approx([float(x["dc_w"]) for x in group])
        assert sum(losses) == pytest.approx(float(case["dc_w"]))
        if float(case["rpm"]) == 14708:
            assert losses == pytest.approx([472.79, 572.64, 580.51, 627.53], abs=0.005)
        estimates = [float(case[k]) for k in ("field_w", "loop360_w", "loop720_w")]
        extra = float(case["cut_extra_w"])
        assert classify(estimates, case["valid"] == "True", extra) == case["adjusted"]
        if float(case["rpm"]) == TOP:
            assert estimates == pytest.approx(r["shaft_w"])
            assert extra == pytest.approx(r["iron_w"] * max(r["cut_edge_rel"]))
            assert min(estimates) - extra - ROAD == pytest.approx(float(case["road_margin_w"]))
            assert min(estimates) - extra - 30000 == pytest.approx(float(case["adjusted_margin_w"]))
    diagnostics = read_csv("diagnostics.csv")
    assert len(diagnostics) == 12
    for d in diagnostics:
        assert float(d["relabel_error_a"]) < 1e-4 and float(d["off_aligned_span_a"]) < 1e-4
        assert float(d["reciprocity_error_h"]) < 1e-10
        assert float(d["closure_wb"]) <= float(d["tolerance_wb"])
        assert d["relabel_mode_changes"] == "0"
