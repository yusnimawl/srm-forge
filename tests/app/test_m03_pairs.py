"""Portable checks of the paired evidence. These require no solver caches."""

from collections import Counter

import numpy as np
import pytest

from examples.m03_1.common import OUT, digest, read, table
from examples.m03_1.pairs import grid_error
from examples.m03_1.reduce import power_balance, summarize
from examples.m03_1.registration import CASES, NOMINAL, check, key

ROOT = OUT / "pairs"


def test_identical_command_pairs_and_missing_refinement():
    motors = read(ROOT / "motors.json")
    check(motors)
    rows = table(ROOT / "points.csv")
    actual = [r["cache"] for r in rows if r["source"] == "new"]
    assert actual == [key(motors, c) for c in CASES]
    raw = read(ROOT / "sources.json")
    assert len(raw) == len(rows) == len({r["cache"] for r in rows}) == 24
    loops = Counter(r["cache"] for r in table(ROOT / "work.csv"))
    for r in rows:
        s = raw[r["cache"]]["scenario"]
        assert digest(s) == r["point"]
        assert s["motor"] == digest(motors[r["id"]])
        assert s["duty"] == digest(read(OUT / "duty.json"))
        assert s["winding_c"] == 120
        for k in ["on_deg", "off_deg", "cap_a", "bus_v", "rpm", "n"]:
            assert s[k] == float(r[k])
        assert r["device_rms"] == r["hot_10s"] == "unknown"
        if not r["field_shaft_w"]:
            assert r["error"] == grid_error(1560, 6, 104)
            assert (
                r["valid"] == "False"
                and r["gate"] == "unresolved"
                and not loops[r["cache"]]
            )
            continue
        assert loops[r["cache"]] == 2
        for method in ("fast", "field"):
            assert float(r[method + "_shaft_w"]) == pytest.approx(
                float(r[method + "_em_w"]) - float(r["iron_w"]) - float(r["drag_w"]),
                abs=1e-6,
            )
        assert r["beyond_iron_fit"] == "True"
        if r["valid"] == "True":
            assert float(r["device_est_a"]) <= 170 and float(r["max_j_a_mm2"]) <= 20
            assert float(r["spread_w"]) <= 50
            assert (r["gate"] == "above") == (float(r["margin_w"]) > 0)
    assert Counter(r["gate"] for r in rows) == {"above": 15, "miss": 6, "unresolved": 3}
    assert not grid_error(1560, 6, 52) and grid_error(1560, 6, 104)


def test_no_promotions_from_invalid_comparator():
    rows = table(ROOT / "points.csv")
    group = []
    for r in rows:
        if r["source"] == "archive" or int(r["rank"]) == 1:
            item = {
                k: float(v)
                if k in ["bus_v", "rpm", "rank", "n", "fast_shaft_w", "field_shaft_w"]
                else v
                for k, v in r.items()
            }
            item["valid"] = r["valid"] == "True"
            group.append(item)
    h, f = summarize(group)
    assert h["fast_rank"] == 0 and h["coupled_rank"] == 1
    assert f["fast_rank"] == f["coupled_rank"] == 0
    assert f["coupled_best_w"] - h["coupled_best_w"] == pytest.approx(
        397.525, abs=0.001
    )
    next(
        r
        for r in group
        if r["rank"] == 1 and r["rpm"] == NOMINAL and r["id"] == "F-7.0"
    )["valid"] = False
    assert "coupled_best_w" not in summarize(group)[1]


def test_endpoint_energy_is_accounted_for():
    i = np.array([[1.0], [2.0], [0.0]])
    psi = np.array([[0.2], [0.7], [0.3]])
    end = np.array([0.201])
    v = np.diff(psi, axis=0, append=end[None, :]) * 300 + 0.2 * i
    raw = {"amps_3": i, "psi_3": psi, "end_psi_3": end, "applied_v_3": v}
    power = power_balance(raw, 3, 100, 0.2)
    assert power["endpoint_w"] == pytest.approx(0.05)
    v[0] += 1
    with pytest.raises(ValueError, match="terminal energy"):
        power_balance(raw, 3, 100, 0.2)


def test_coverage_no_double_count():
    coverage = table(ROOT / "coverage.csv")
    assert len(coverage) == 5
    for r in coverage:
        assert (
            int(r["guarded_pairs"])
            == sum(int(r[k]) for k in ("low", "nominal", "dog", "other"))
            == sum(int(r[k]) for k in ("V295_valid", "V300_valid", "V355_valid"))
        )
        assert r["blind"] == "60" and r["population_labels"] == "none"
    assert sum(int(r["guarded_pairs"]) for r in coverage) == 21
    grid = table(ROOT / "grid.csv")
    assert len(grid) == 90 and all(abs(float(r["delta_w"])) < 1e-6 for r in grid)


def test_cost_reconciles_every_reservation():
    spent = 0
    for r in table(OUT / "cost.csv"):
        assert float(r["base"]) == pytest.approx(spent, abs=0.001)
        assert 0 < float(r["seconds"]) <= float(r["cap"]) <= 8500
        assert spent + int(r["cap"]) <= 21600
        spent += float(r["seconds"])
    assert spent <= 21600
