"""Check assembly and dense algebra only, without dispatching an FE worker."""

from types import SimpleNamespace

import numpy as np
import pytest

from examples.converter.r26 import plan
from examples.converter.r26.cholesky import Symmetric, TriangleMatrix
from examples.converter.static_batch import authorize
from srmcore.materials.laws import VACUUM
from srmcore.physics.fem import tangent_element_matrices


def test_lower_scatter():
    tri = np.array([[1, 0, 2], [1, 3, 2]])
    free = np.array([1, 2, 3])
    m = TriangleMatrix(tri, free, 4)
    blocks = np.array([np.outer(v, v) for v in [[1, 2, 3], [5, -7, 9]]])
    K = np.zeros((4, 4))
    for t, b in zip(tri, blocks, strict=True):
        K[np.ix_(t, t)] += b
    actual = np.zeros((3, 3))
    actual[m.row, m.col] = m.assemble(blocks[:, m.a, m.b])
    np.testing.assert_allclose(actual, np.tril(K[1:, 1:]))
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)


def test_symmetric_factor():
    pytest.importorskip("cvxopt")
    p = SimpleNamespace(
        nodes=np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float),
        dirichlet_nodes=np.array([0]),
        triangles=np.array([[1, 0, 2], [1, 3, 2]]),
        laws=[VACUUM],
        element_law=np.array([0, 0]),
    )
    s = Symmetric(p)
    a = np.arange(4, dtype=float)
    rhs = np.column_stack((a, a * a))
    for nu in (np.array([2.0, 1.0]), np.array([3.0, 5.0])):
        dn = np.array([0.1, 0.2])
        blocks = tangent_element_matrices(s.g, s.area, p.triangles, nu, dn, a)
        K = np.zeros((4, 4))
        for t, b in zip(p.triangles, blocks, strict=True):
            K[np.ix_(t, t)] += b
        expected = np.linalg.solve(K[1:, 1:], rhs[1:])
        np.testing.assert_allclose(s.solve_tangent(a, nu, dn, rhs)[1:], expected)
        np.testing.assert_allclose(s.solve_tangent(a, nu, dn, a)[1:], expected[:, 0])
