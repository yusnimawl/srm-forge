import csv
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
