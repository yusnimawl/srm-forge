from dataclasses import replace

import numpy as np
import pytest

from examples.converter.r62.run import (
    ADVANCE,
    BASE,
    CASE,
    HERE,
    digest,
    read,
    registration,
    validate_prefix,
)


def test_upstream_135_rejection():
    d = BASE / "m01-r61"
    a, b = read(d / "split.json")
    assert a["dt"] == 50 and b["dt"] == 100 and a["trip"] and not b["trip"]
    assert b["max_a"] < 135 < a["max_a"]
    w = read(d / "comparison.json")
    assert not w["agree"] and w["difference"]["conversion_span_w"] > 50
    assert w["difference"]["peak_a"] == pytest.approx(
        w["fine"]["devices"]["D1"]["peak_a"][2]
        - w["coarse"]["devices"]["D1"]["peak_a"][2]
    )
    for r in (a, b):
        assert (
            r["radius_a"] <= 1.27
            and r["timing_ns"] <= 100
            and abs(r["residual_w"]) <= 5
        )


@pytest.mark.parametrize("dt", (50, 100))
def test_retains_frozen_angles_and_rejects_divergent_prefix(dt):
    assert digest(registration()) == digest(read(HERE / "plan.json"))
    v = CASE.vector(dt)
    assert v[18] == 150
    np.testing.assert_array_equal(np.flatnonzero(v != ADVANCE.vector(dt)), [18])
    with pytest.raises(ValueError):
        replace(CASE, limit=151).vector(dt)
    g = np.array([[3, 3, 0, 0]])
    t = {"gates": g, "duty": np.ones_like(g), "amps": np.full_like(g, 134)}
    validate_prefix(t, g)
    for key, bad in (("duty", g), ("amps", t["amps"] + 1), ("gates", 1 - g)):
        with pytest.raises(ValueError, match="pre-trip"):
            validate_prefix({**t, key: bad}, g)


def test_absolute_clock_and_coverage_for_relative_batches():
    from examples.converter.r62 import settle as s

    assert digest(s.registration()) == digest(read(HERE / "settle.json"))
    assert s.clock(0) == s.parent.SWITCH and s.clock(33) == s.end_ns(180)
    start = 33
    for stop in s.STOPS:
        s.check_schedule(start, stop)
        start = stop
    with pytest.raises(ValueError):
        s.check_schedule(33, 63)
    for a in (63, 99):
        assert (
            len(
                {
                    int(((s.START + (s.ORIGIN + j) * s.PITCH) % 50000) // 2500)
                    for j in range(a, a + 36)
                }
            )
            == 20
        )
