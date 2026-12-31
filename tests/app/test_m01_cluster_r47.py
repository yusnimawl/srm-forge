from collections import Counter

import pytest

from examples.converter.r47.cluster import analyze, failure


@pytest.fixture(scope="module")
def cluster():
    fields, scores = analyze()
    return (
        {row["time_us"]: row for row in fields},
        {
            (
                row["time_us"],
                row["model"],
                row["potential"],
                row["angular_width_rad"],
            ): row
            for row in scores
        },
    )


def test_phase_a_misses_with_consistent_field_and_effective_gates(cluster):
    fields, scores = cluster
    for time, angle, expected, watts in (
        (2018, 4.007092256203233, 1.1990311135742782, 99.1406398557917),
        (2025, 4.020991981571629, 1.1885292343650629, 73.68879459187318),
    ):
        field = fields[time]
        assert field["theta_rad"] == pytest.approx(angle)
        assert field["incoming_gates"] == field["outgoing_gates"] == "3300"
        assert field["min_uH"] > 550
        assert field["torque_comparator_gap_W"] < 1
        assert field["legendre_residual_J"] < 1e-12
        assert field["r45_pair"] == "2-3"
        assert 0 < field["r45_projection"] < 1
        row = scores[time, "r45 segment", "stored", None]
        assert row["limit_failure"] == "linkage"
        assert row["worst_phase"] == "A"
        assert row["signed_linkage_error_mWb_A"] == pytest.approx(expected)
        assert row["signed_torque_error_W"] == pytest.approx(watts)
    assert fields[2018]["sample_age_us"] == 43
    assert fields[2025]["sample_age_us"] == 0
    assert fields[2025]["incoming_duty_A"] != fields[2025]["outgoing_duty_A"]


def test_projection_response_and_iteration_statuses_are_unscored(cluster):
    _, scores = cluster
    checks = [
        (2075, "r45 segment", "stored", None, "outside"),
        (2082.733, "r45 segment", "stored", None, "projection"),
        (2018, "r46 initial", "stored", "0.07", "response"),
        (2025, "r46 initial", "stored", "0.07", "iteration"),
    ]
    for time, model, potential, width, expected in checks:
        row = scores[time, model, potential, width]
        assert row["status"] == expected
        assert row["limit_failure"] == "guard"
        assert row["max_linkage_error_mWb"] is None
        assert row["torque_error_W"] is None
    assert Counter(
        row["limit_failure"] for row in scores.values() if row["model"] == "r46 regularized"
    ) == {"none": 7, "linkage": 12, "torque": 18, "both": 11}


def test_both_error_thresholds_are_inclusive():
    assert failure("within", 1, 250) == "none"
    assert failure("miss", 1.001, 250) == "linkage"
    assert failure("miss", 1, 250.001) == "torque"
    assert failure("miss", 1.001, 250.001) == "both"
