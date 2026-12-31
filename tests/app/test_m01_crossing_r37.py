import itertools

import pytest

from examples.converter.r14.bridge import bridge
from examples.converter.r37 import plan
from examples.converter.static_batch import authorize


def test_pinned_prefix_and_stop(tmp_path):
    p, u, _ = plan.prefix(bridge(tmp_path))
    assert p["end"] == 825000 and u[3] == pytest.approx(0.93281082)
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)


def test_original_failure_is_evaluated_exactly_once():
    s = 1125000
    rows = list(plan.cut([{"start": s, "end": s + 50000}], s, 10000))
    assert sum(q["end"] == 1144100 for q in rows) == 1
    assert all(q["end"] == r["start"] for q, r in itertools.pairwise(rows))
    assert sum(q["end"] - q["start"] for q in rows) == 50000
