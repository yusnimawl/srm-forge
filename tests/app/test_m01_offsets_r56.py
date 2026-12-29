"""Test carrier equivalence including ideal clamp requests and reject interior duty."""

import csv

import numpy as np
import pytest

from examples.converter.r14.bridge import bridge, step
from examples.converter.r57.offset import check_driver, compile_offsets
from examples.converter.r57.run import BASE, PITCH, START, end_ns


@pytest.mark.parametrize("dt", [50, 100])
def test_extremes_only(tmp_path, dt):
    lib = bridge(tmp_path)
    lib.init(dt * 1e-9, 0)
    d = np.repeat(
        np.array([[-1.0, 1.0, 0.0, 1.0], [1.0, 0.0, 1.0, -1.0], [0.0, 1.0, -1.0, 0.0]]),
        50,
        axis=0,
    )
    g, v = map(
        np.array,
        zip(*(step(lib, k * dt * 1e-9, row) for k, row in enumerate(d)), strict=True),
    )
    shift = compile_offsets(tmp_path)
    rows = check_driver(shift, dt, d, g, v)
    assert len(rows) == 4 and sum(q["unequal"] for q in rows) == 0
    d[5, 1] = 0.5
    with pytest.raises(ValueError, match="event architecture"):
        check_driver(shift, dt, d, g, v)


def test_capture_coverage():
    for j in range(21, 181, 3):
        assert 0 <= end_ns(j) - START - j * PITCH < 500
    with (BASE / "m01-r56/offsets.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 8 and sum(int(r["phase_steps"]) for r in rows) == 5720544
    assert all(
        int(r["unequal"]) == 0 and float(r["max_voltage_delta"]) == 0 for r in rows
    )
