import csv

import pytest

from examples.converter.r48.plan import BASE, read
from examples.converter.r57_loss import sampled

DEST = BASE / "m01-r57"


def test_regional_debit_reconciliation():
    with (DEST / "ledger.csv").open() as f:
        rows = list(csv.DictReader(f))
    with (DEST / "iron.csv").open() as f:
        regions = list(csv.DictReader(f))
    assert len(rows) == 8
    for r in rows:
        parts = [
            q for q in regions if all(r[k] == q[k] for k in ("through", "samples"))
        ]
        assert len(parts) == 4 and any(q["outside_fit"] == "True" for q in parts)
        for key in ("laser_w", "iron_w"):
            assert sum(float(q[key]) for q in parts) == pytest.approx(float(r[key]))
        assert float(r["converted_w"]) - sum(
            float(r[k]) for k in ("iron_w", "laser_w", "drag_w")
        ) == pytest.approx(float(r["adjusted_w"]))
    assert read(DEST / "coverage.json")["max_gap_a"] < 0.015


def test_missing_trajectory_refuses_loss_interpolation(tmp_path):
    with pytest.raises(ValueError, match="coverage"):
        list(sampled(tmp_path, 0, 100))
