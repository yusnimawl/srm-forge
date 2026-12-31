import pytest

from examples.converter.r14.bridge import bridge
from examples.converter.r31 import plan
from examples.converter.static_batch import authorize


def test_feedback_registration():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    assert plan.digest(plan.generate()) == plan.digest(plan.PLAN)
    assert plan.STOP - plan.START == 11 * plan.CARRIER


def test_prefix_and_step(tmp_path):
    lib = bridge(tmp_path)
    prev, duty, _ = plan.prefix(lib)
    assert prev["end"] == 275000
    assert duty[3] == pytest.approx(0.8691882424977919)
    gates = plan.schedule(lib, duty, plan.START)
    assert gates[0]["duty"] == duty.tolist()
    rows = list(plan.cut(gates, plan.START, 10000))
    assert rows[-1]["end"] == 325000
    assert all(0 < q["end"] - q["start"] <= 10000 for q in rows)
    assert plan.request(prev, rows[0])["extra"] > 0
    with pytest.raises(ValueError, match="initial state"):
        plan.request(prev, rows[1])
    with pytest.raises(ValueError, match="window"):
        list(plan.cut(gates[:-1], plan.START, 10000))
