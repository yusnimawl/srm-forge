"""Timing evidence from the public zero-offset trace only."""

import csv
import json

import pytest

from examples.converter.r51.timing import audit, feedback_edges, gate_edges


def test_saved_commutation_timing(tmp_path):
    summary = audit(tmp_path)
    assert summary == json.loads((tmp_path / "timing.json").read_text())
    assert summary["previous_request_latch_values_checked"] == 2760
    assert summary["excluded_pwm_chop_edges"] == 1118
    assert summary["all"]["applied"]["mean_mech_deg"] == pytest.approx(
        8.545063033854039
    )
    assert summary["all"]["gate"]["mean_mech_deg"] == pytest.approx(8.590571353854038)
    for phase in "ABCD":
        for edge in ("on", "off"):
            group = summary["by_phase"][phase][edge]
            assert group["ideal_events"] == 64
            for stage in ("request", "applied", "gate"):
                assert group[stage]["count"] == 64
                assert group[stage]["outside_saved_coverage"] == 0

    with (tmp_path / "timing.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 512
    for row in rows:
        assert float(row["ideal_ns"]) <= int(row["request_ns"])
        assert int(row["applied_ns"]) - int(row["request_ns"]) == 50_000
        assert int(row["gate_ns"]) - int(row["applied_ns"]) == (
            600 if row["edge"] == "on" else 200
        )


def test_previous_latch_uses_the_exact_fractional_request():
    prefix = {
        "samples": [{"ns": 25_000, "request": [0.8, -1, -1, -1], "duty": [-1] * 4}],
        "snapshots": [{"ns": 75_000}],
    }
    row = {
        "ns": "75000",
        **{f"request_{p}": "-1" for p in "ABCD"},
        **{f"duty_{p}": "-1" for p in "BCD"},
        "duty_A": "0.81",
    }
    with pytest.raises(ValueError, match="previous request latch at 75000"):
        feedback_edges([row], prefix, 50_000, 25_000, 100_000, lambda ns, j: 0, (1, 2))


def test_gate_timing_excludes_upper_switch_chopping():
    window = {
        "start_ns": 0,
        "end_ns": 50_000,
        "step_ns": 50,
        "gates": {
            "first": [0] * 4,
            "last": [0] * 4,
            "effective": [[600, 0, 3], [1000, 0, 1], [4000, 0, 3], [5000, 0, 0]],
        },
    }
    edges, chops = gate_edges([window])
    assert edges == {(600, "A", "on"), (5000, "A", "off")}
    assert chops == 2
