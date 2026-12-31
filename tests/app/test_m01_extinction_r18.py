"""Check predeclared boundaries without invoking the trajectory or FE."""

import numpy as np
import pytest

from examples.converter.r15.run import PLAN as FIELDS
from examples.converter.r18.run import (
    HERE,
    STEP,
    check_state,
    forecast,
    guards,
    read,
    restore,
)


def test_static_references():
    m = restore()
    for q in FIELDS["states"][5:]:
        end = round((float(q["label"][4:]) + 75.6) * 1000)
        H = m.curve(q["tick"] * STEP)
        np.testing.assert_allclose(forecast(end, H), q["amps"], atol=1e-10)
    g = guards()
    assert g == read(HERE / "plan.json")
    H = m.curve(FIELDS["states"][-1]["theta"])
    x = forecast(180600, H)
    diag = {"ns": 180600, "matrix": H, "amps": x, "pivots": [1e-4, 1e-4]}
    assert check_state(g, diag) == 0
    for change in (
        {"ns": 180650},
        {"pivots": [0]},
        {"amps": x - [0, 0, 1, 0]},
        {"amps": x + [1, 0, 0, 0]},
    ):
        with pytest.raises(ValueError):
            check_state(g, {**diag, **change})
