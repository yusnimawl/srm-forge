"""Checks on offline controls, hidden objectives, area integration and cut geometry."""

from types import SimpleNamespace as NS

import numpy as np
import pytest

from examples.drive_lab import joint
from examples.drive_lab.maps import finalists, fixed
from examples.drive_lab.search import area, benchmark, improvement, posterior
from examples.drive_lab.topology import cut, window
from srmapp.stack import RATED_ALLOWANCE
from srmcore.topology.imported import iron_areas, to_segments


def test_fixed_design_preserves_winding_and_distinguishes_reference_turns():
    rows = list(finalists())
    assert [k for k, _, _ in rows] == ["section-00", "section-06", "section-10"]
    for _, shape, length in rows:
        inputs, ref, w = fixed(shape, length)
        assert w.turns == 59 and w.paths == 2 and w.current == 170
        assert inputs.j_limit == 20e6
        assert ref.machine.stack_length == pytest.approx(length / 1000)
        assert ref.machine.iron == inputs.design.machine.iron


def test_area_and_expected_gain_against_hand_rectangles():
    masses = np.array([6.0, 3.0, 4.0, 5.0, 2.0, 8.0])
    powers = np.array([8.0, 5.0, 4.0])
    assert area(masses[:3], powers, 10.0) == 47.0
    gain = improvement(masses, np.full(6, 6.0), np.zeros(6), [0, 1, 2], powers, 10.0)
    assert gain == pytest.approx([0.0, 3.0, 2.0, 1.0, 9.0, 0.0])
    m, sd = posterior(masses[:, None], [0, 1, 2], powers)
    assert np.allclose(m[:3], powers, atol=1e-4)
    assert max(sd[:3]) < 0.01 < sd[3]


def test_equal_budgets_without_repetition_or_lookahead():
    calls = []

    def evaluate(mm, f):
        calls.append((mm, f))
        return {"min_em_kw": 0.2 * mm * f}

    model = NS(inputs=fixed(*next(iter(finalists()))[1:])[0], evaluate=evaluate)
    runs = benchmark({"fake": model}, 3, budget=10)
    assert len(calls) == 30
    assert runs["bayes"][:6] == runs["latin"][:6] == runs["nsga"][:6]
    for trial in runs.values():
        assert len({(r["mm"], r["fraction"]) for r in trial}) == 10
        assert np.all(np.diff([r["area"] for r in trial]) >= -1e-10)


def test_multiple_holes_in_each_yoke_preserve_outer_and_bore():
    _, s, l = list(finalists())[1]
    m = fixed(s, l)[0].design.machine
    frame = {"xy": np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]), "b": np.ones(4)}
    model, dxf = cut(m, {"rotor": frame, "stator": frame})
    assert dxf and model.iron.stator_bore == m.iron.stator_bore
    assert model.iron.rotor_outer == m.iron.rotor_outer
    assert (len(model.iron.stator_holes), len(model.iron.rotor_holes)) == (8, 6)
    removed = np.subtract(iron_areas(m.iron), iron_areas(model.iron)) * 1e6
    # Canonical coordinates round to 0.1 µm. Bound the area change by
    # total perimeter times the maximum displacement at each vertex.
    bounds = []
    for holes in (model.iron.stator_holes, model.iron.rotor_holes):
        perimeter_mm = sum(
            np.linalg.norm(np.subtract(e.end, e.start)) * 1000 for h in holes for e in to_segments(h)
        )
        bounds.append(perimeter_mm * np.sqrt(2) * 0.00005)
    assert np.all(np.abs(removed - [8 * 32, 6 * 12]) <= bounds)
    with pytest.raises(ValueError, match="solid yokes"):
        cut(model, {})


def test_field_moves_the_contour_and_bad_fields_fail_closed():
    points = np.mgrid[0.014:0.026:80j, -0.01:0.01:80j].reshape(2, -1).T

    def profile(b):
        return window(points, b, 0.02, 1, 0.003, 0.005, 12.0)

    constant = profile(np.ones(len(points)))
    biased = profile(1.0 + 15 * (points[:, 0] - 0.02))
    x, y = constant.T
    assert (x @ np.roll(y, -1) - y @ np.roll(x, -1)) * 5e5 == pytest.approx(12.0, abs=1e-9)
    assert biased[:, 0].mean() < constant[:, 0].mean() - 1e-5
    with pytest.raises(ValueError, match="RMS field"):
        profile(np.full(len(points), np.nan))


@pytest.mark.parametrize("mode", ["full", "fallback", "peak", "rms", "unsettled", "invalid"])
def test_coupling_requires_full_request_and_all_screens(monkeypatch, mode):
    asks = []

    def stroke(raw, ref, w, bus, rpm, need, **kwargs):
        asks.append(need)
        if len(asks) == 1 and mode == "fallback":
            return None
        return NS(
            required_nm=need,
            rpm=rpm,
            unsettled=mode == "unsettled",
            strength=1.0,
            last_change=0.0,
            flux_residual=0.0,
            loss_torque_nm=need * RATED_ALLOWANCE,
            passes=3,
            currents=np.array([[150.0]]),
            i_rms_phases=[110.0 if mode == "rms" else 80.0],
            torque_coupled_nm=np.nan if mode == "invalid" else 40.0,
            ripple_coupled=0.2,
            theta_on=0.2,
            theta_off=0.8,
            current_limit=150.0,
            angles=np.zeros(16),
        )

    monkeypatch.setattr(joint, "coupled_stroke", stroke)
    monkeypatch.setattr(joint, "ripple_half", lambda *a: [21.0 if mode == "peak" else 19.0])
    w = NS(paths=2, copper_area=2.5e-6, current=150.0)
    req = NS(bus_voltage_v=355.0, phase_current_a=170.0)
    model = NS(
        inputs=NS(requirements=req, j_limit=20e6), raw=None, ref=None, design=lambda mm: (None, None, w, None)
    )
    row, _ = joint.joint(model, 80.0, {"rpm": 10000.0, "torque_nm": 29.0}, None, 1)
    assert asks[0] == pytest.approx(90 / np.pi)
    assert len(asks) == (2 if mode == "fallback" else 1)
    assert row["accepted"] is (mode == "full")
    assert row["current_check"] == "sampled-only"
    assert row["full_request"] is (mode != "fallback")


def test_no_partial_output_or_overwrite(tmp_path, monkeypatch):
    from examples.drive_lab import __main__ as cli

    out = tmp_path / "new"
    args = ["drive_lab", "--output", str(out), "--cache", str(tmp_path / "cache")]
    monkeypatch.setattr("sys.argv", args)
    with pytest.raises(SystemExit):
        cli.main()
    args.append("--solve")
    machine = NS(model_dump_json=lambda **kw: "{}")
    monkeypatch.setattr(cli, "run", lambda *a: ({"bad": np.nan}, machine, b"test"))
    with pytest.raises(ValueError):
        cli.main()
    assert not out.exists()
    monkeypatch.setattr(cli, "run", lambda *a: ({"good": 1}, machine, b"test"))
    cli.main()
    assert {p.name for p in out.iterdir()} == {"cut.dxf", "cut.json", "results.json"}
    with pytest.raises(SystemExit):
        cli.main()
    assert (out / "cut.dxf").read_bytes() == b"test"


def test_record_matches_physical_units_and_blind_trial_scores():
    import json
    import math

    from examples.drive_lab.maps import SOURCE

    record = json.loads((SOURCE.parents[1] / "drive-lab/results.json").read_text())
    assert set(record["cases"]) == {"section-00", "section-06", "section-10", "cut"}
    for item in record["cases"].values():
        screen = item["screen"]
        assert screen["filled"] == 0
        w = screen["winding"]
        assert (w["turns_per_pole"], w["paths"], w["strands"], w["reference_turns"]) == (59, 2, 1, 20)
        assert w["reference_current_a"] == pytest.approx(w["device_peak_a"] * 59 / 40)
        for p in screen["points"]:
            assert p["rms_a"] == pytest.approx(p["j_rms"] * w["area_per_path_mm2"] * 2)
        assert len(item["coupled"]) == 2
        for point in item["coupled"] + item.get("more_angles", []):
            assert point["current_check"] == "sampled-only"
            factor = point["rpm"] * math.pi / 30000
            assert point["target_nm"] * factor == pytest.approx(30.0)
            assert point["adjusted_nm"] * factor == pytest.approx(point["adjusted_kw"])
            assert point["allowance_nm"] * factor == pytest.approx(3.6)
            assert not point["accepted"] or (
                point["peak_with_ripple_a"] <= 170
                and point["j_rms"] <= 20
                and point["full_request"]
                and point["adjusted_kw"] >= 30.0
            )

    def identity(row):
        return row["section"], row["mm"], row["fraction"]

    grid = {identity(row): row for row in record["grid"]["rows"]}
    assert len(grid) == 90
    for trials in record["trials"].values():
        for rows in trials.values():
            assert len({identity(row) for row in rows}) == len(rows) == 18
            for row in rows:
                assert row["kw"] == pytest.approx(grid[identity(row)]["kw"])
            # Integrate by power bands, independently of the mass-sorted implementation.
            value = 0.0
            prior = 0.0
            for kw in sorted({r["kw"] for r in rows}):
                value += (kw - prior) * (30 - min(r["kg"] for r in rows if r["kw"] >= kw))
                prior = kw
            assert value == pytest.approx(rows[-1]["area"])


def test_wrong_map_or_current_range_cannot_supply_search():
    from examples.drive_lab.controls import verify_map
    from srmcore.maps.identity import design_hash

    _, ref, w = fixed(*next(finalists())[1:])
    raw = NS(
        complete=True,
        design_hash=design_hash(ref),
        preset="screening",
        circuits=tuple("ABCD"),
        excited="A",
        currents=[0.0, 170 * 59 / 2 / 20],
    )
    verify_map(raw, ref, w)
    for replacement in (
        {"design_hash": "other"},
        {"currents": [0.0, 170.0]},
        {"excited": "B"},
        {"complete": False},
    ):
        with pytest.raises(ValueError):
            verify_map(NS(**(vars(raw) | replacement)), ref, w)
