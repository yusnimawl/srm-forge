import pytest

from examples.converter.r14.bridge import bridge
from examples.converter.r44 import plan
from examples.converter.static_batch import authorize


def test_reconstruct_controller_and_gates(tmp_path):
    p, u, _ = plan.prefix(bridge(tmp_path))
    assert p["end"] == 1375000 and list(u) == [1, -1, -1, 1]
    assert plan.STOP - plan.START == 21 * plan.CARRIER
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)


def test_reject_changed_feedback(tmp_path, monkeypatch):
    old = plan.read(plan.PREVIOUS)
    old["samples"][-1]["amps"][1] += 0.1
    monkeypatch.setattr(plan, "read", lambda path: old)
    with pytest.raises(ValueError, match="prefix order"):
        plan.prefix(bridge(tmp_path))


def test_actual_boundary_is_outside_transverse_accuracy():
    from examples.converter.r43.surface import models
    from examples.converter.r44.rebuild import transfer

    r = transfer(models(), plan.read(plan.BASE / "m01-r37/n1375000.json"))
    assert r["co"] == r["stored"] == "miss"
    assert 31 < r["transverse_A"] < 33
