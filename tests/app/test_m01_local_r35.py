import numpy as np
import pytest

from examples.converter.r32.probes import chart
from examples.converter.r35 import plan
from examples.converter.static_batch import authorize


def test_only_one_interval_changes():
    before = chart()
    after, j = plan.build()
    assert min(after.bound()) > 1
    for name in ("H", "p", "w", "u"):
        l, r = getattr(before, name), getattr(after, name)
        np.testing.assert_array_equal(l.c[:, :j], r.c[:, :j])
        np.testing.assert_array_equal(l.c[:, j + 1 :], r.c[:, j + 4 :])
        for t in before.x[j : j + 2]:
            for side in (np.nextafter(t, -np.inf), np.nextafter(t, np.inf)):
                for n in (0, 1):
                    np.testing.assert_allclose(
                        l(side, n), r(side, n), rtol=1e-9, atol=1e-9
                    )
    for t in before.x[j : j + 2]:
        i = before.u(t) + [0.2, 0, 0.01, 0.3]
        for k, v in before.state(t / plan.STEP, i).items():
            np.testing.assert_allclose(v, after.state(t / plan.STEP, i)[k], atol=1e-9)


def test_new_center():
    m, j = plan.build()
    r = plan.read(plan.BASE / "m01-r33/rejected.json")
    np.testing.assert_allclose(m.u(r["theta"]), r["amps"], atol=1e-12)
    assert len(list(plan.vectors(m, j))) == 8
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)


def test_two_probes_per_corrected_cell():
    from examples.converter.r35.rebuild import checks

    data = list(checks())
    assert len(data) == 8
    for left, right in zip(data[::2], data[1::2], strict=True):
        for key in ("chord_low_nm", "chord_high_nm"):
            assert left[key] == right[key]
