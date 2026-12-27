import numpy as np

from examples.converter.r42.schedule import admissible, build, chart, held


def test_delayed_voltage():
    x = np.ones((25, 4), bool)
    x[1, 1] = False
    h = held(x, 600)
    assert not h[:12].any() and h[12, 0] and not h[12:14, 1].any() and h[14, 1]
    assert held(x, 200)[4, 0]


def test_prefix_not_ruled_out():
    for start, m in [(275000, build()[0]), (825000, chart())]:
        assert not admissible(m, start, 0, 0)["excluded"]
