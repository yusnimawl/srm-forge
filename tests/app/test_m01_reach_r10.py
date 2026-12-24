"""Verify registration only, without importing a field solver."""

import pytest

from examples.converter.r10.run import PLAN, authorize, generate


def test_reach_registration():
    assert generate() == PLAN
    rows = PLAN["states"]
    assert len(rows) == PLAN["attempts"] == 7
    assert all(x["amps"] == rows[0]["amps"] for x in rows[:5])
    assert all(x["control"] is None for x in rows)
    assert [x["tick"] for x in rows[:5]] == [35.4, 34.5, 36.5, 37.5, 39.5]
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize({}, None)
