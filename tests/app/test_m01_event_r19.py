"""Event localization on saved endpoints only."""

import numpy as np
import pytest

from examples.converter.r19 import plan
from examples.converter.r19.event import event
from examples.converter.static_batch import authorize


def test_extinction_bracket():
    for ns in (50, 100, 200):
        r = event(ns)
        assert 170400 < r["time_ns"] < 170400 + ns
        assert abs(r["residual_wb"]) <= 1e-12 and r["open_a_margin_wb"] > 0


def test_static_cases():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    for (label, t, i), q in zip(
        plan.static_cases(plan.restore()), plan.PLAN["states"], strict=True
    ):
        assert (label, t) == (q["label"], q["tick"])
        np.testing.assert_allclose(i, q["amps"])
