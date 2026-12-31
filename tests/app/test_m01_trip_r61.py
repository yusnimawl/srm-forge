import csv
import itertools
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pytest

from examples.converter.r60 import run as trial
from examples.converter.r61.run import (
    ADVANCE,
    BASE,
    CASE,
    HERE,
    digest,
    read,
    registration,
)


@pytest.mark.parametrize("dt", [50, 100])
def test_higher_comparator_registered_and_independent_of_angles(dt, tmp_path):
    assert digest(registration()) == digest(read(HERE / "plan.json"))
    np.testing.assert_array_equal(
        np.flatnonzero(CASE.vector(dt) != ADVANCE.vector(dt)), [18]
    )
    assert CASE.vector(dt)[18] == 135
    for other in (replace(CASE, limit=150), replace(CASE, on=17)):
        with pytest.raises(ValueError):
            other.vector(dt)
    lib = trial.old.compile_bridge(tmp_path)
    n = trial.SWITCH // dt
    i = np.zeros((n + 5000 // dt, 4))
    i[n:, 0] = 128
    g = trial.reference(lib, dt, i)
    with patch.object(trial, "ADVANCE", CASE):
        free = trial.reference(lib, dt, i)
        i[n:, 0] = 135
        tripped = trial.reference(lib, dt, i)
    assert free[-1, 0] == 3 and g[-1, 0] == tripped[-1, 0] == 1
    np.testing.assert_array_equal(free[:n], g[:n])


def test_clamp_opportunity_and_ledger():
    root = BASE / "m01-r60"
    with (root / "clamps.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 10 and {r["phase"] for r in rows} == {"B", "C"}
    for step in ("50", "100"):
        events = [r for r in rows if r["step_ns"] == step]
        assert len(events) == 5
        for r in events:
            assert float(r["withheld_mwb"]) == pytest.approx(
                float(r["freewheel_ns"]) * 295e-6
            )
            assert 125.29 <= float(r["command_a"]) <= float(r["peak_a"]) < 125.4
    with (root / "ledger.csv").open() as f:
        for r in csv.DictReader(f):
            assert float(r["adjusted_w"]) == pytest.approx(
                float(r["converted_w"])
                - sum(float(r[k]) for k in ("iron_w", "laser_w", "drag_w"))
            )


def test_refinement_only_shortens_near_coincident_event(monkeypatch):
    from examples.converter.r61 import grazing as g

    def direct(ctx, folder, q):
        return {**q, "amps": np.zeros(4), "psi": np.zeros(4)}

    monkeypatch.setattr(g.old, "direct", direct)
    monkeypatch.setattr(g.old, "request", lambda prev, q: q)
    begin = g.EDGE - 40000
    end = g.EDGE + 30000
    guide = np.zeros((end // 50, 4), np.uint8)
    guide[: g.EDGE // 50, 1] = 3
    prefix = {
        "ns": [begin],
        "amps": [np.zeros(4)],
        "flux": [np.zeros(4)],
        "gates": np.array([[0, 3, 0, 0]]),
    }
    r = g.dense(None, None, guide, prefix, end, lambda: None)
    assert r[0]["start"] == begin and r[-1]["end"] == end
    assert g.PLAN["max_step_ns"] == 10000 and r[0]["end"] - begin == 10000
    assert all(a["end"] == b["start"] for a, b in itertools.pairwise(r))
    assert sum(a["end"] - a["start"] == 500 for a in r) >= 40


def test_grid_specific_placement_preserves_physical_event_times():
    from examples.converter.r61.split import expand

    g = np.array([[3, 0, 3, 3], [0, 0, 3, 3], [0, 0, 1, 3]])
    assert np.array_equal(expand(g, 100, 300), g[[0, 0, 1, 1, 2, 2]])
    assert np.array_equal(expand(g, 50, 150), g)
    with pytest.raises(ValueError):
        expand(g, 100, 400)


@pytest.mark.parametrize("dt", (50, 100))
def test_precharge_delay_spans_multiple_placement_intervals(dt, monkeypatch):
    from examples.converter.r61.pending import Placement, old

    monkeypatch.setattr(old, "CASE", CASE)
    p = Placement(dt)
    assert p.crossing([1], [135], [133], 0, 500) == (500, None)
    assert p.crossing([1], [133], [132], 500, 1000) == (850 if dt == 50 else 900, 0)
    assert p.crossing([3], [132], [132], 1000, 1500) == (1500, None)
    assert p.crossing([1], [135], [133], 1500, 2000) == (2000, None)
    assert p.crossing([0], [133], [132], 2000, 2500) == (2500, None)
    assert not p.due
