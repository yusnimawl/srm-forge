import numpy as np

from examples.converter.r35.local import build
from examples.converter.r38.sparsity import earlier, omitted
from examples.converter.r38.transfer import probe, transformations


def test_symmetries():
    ops = list(transformations())
    assert len(ops) == 16
    for direction, r, U in ops:
        np.testing.assert_array_equal(U.T @ U, np.eye(4))
        for j in range(4):
            assert abs(U[(direction * j - r) % 4, j]) == 1
    for i in (0, 8):
        np.testing.assert_array_equal(ops[i + 4][2], -ops[i][2])


def test_static_score_matches_inside_guard():
    m, _ = build()
    t = m.x[10]
    i = m.u(t) + 0.04
    d, p, nm = probe(m, t, i)
    ref = m.state(t / (np.pi / 624), i)
    np.testing.assert_allclose(p, ref["psi"])
    np.testing.assert_allclose(nm, ref["nm"])
    np.testing.assert_allclose(d, 0.08)
    assert len(list(omitted(earlier, 2))) == 36
