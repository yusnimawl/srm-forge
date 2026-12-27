from examples.converter.r33 import run as prior
from examples.converter.r36 import run


def test_stopped_step_remains_guarded():
    plan = run.read(run.HERE / "plan.json")
    old = prior.guards()
    assert plan["steps_ns"] == old["steps_ns"] == [200, 100, 50]
    assert plan["radius_a"] == old["radius_a"] == 1.27
    assert plan["guard_a"] == old["guard_a"] == 170
    assert run.pulse is prior.pulse
    assert plan["parent"] == run.PARENT
