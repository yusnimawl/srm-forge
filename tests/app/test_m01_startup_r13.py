import pytest

from examples.converter.r13.plan import requests, restore
from examples.converter.r13.run import PLAN, authorize


def test_offsets():
    states = list(requests(restore()))
    assert len(states) == PLAN["attempts"] == 12
    assert [
        "".join(a for a, i in zip("ABCD", q["amps"], strict=True) if i > 0)
        for q in states[::3]
    ] == ["BCD", "BC", "BC", "CD"]
    assert all(q["tick"] % 1 != 0 and q["amps"][0] == 0 for q in states)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize({}, None)
