"""Algebra checks with no motor solve."""

from types import SimpleNamespace

import numpy as np
import pytest

from examples.converter.r26.cholesky import Symmetric
from examples.converter.r51.fast import compile_kernel, same, variant
from srmcore.materials.laws import VACUUM


def test_symbolic_only_for_identical_pattern():
    free = np.array([1, 2, 3])
    tri = np.array([[0, 1, 2], [2, 1, 3]])
    key = (4, tri, free)
    assert same(key, tri, free, 4)
    assert not same(key, tri[:, ::-1], free, 4)
    assert not same(key, tri, free - 1, 4)
    assert not same(key, tri, free, 5)


def test_changed_values_are_refactored(tmp_path):
    pytest.importorskip("cvxopt")
    p = SimpleNamespace(
        nodes=np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float),
        dirichlet_nodes=np.array([0]),
        triangles=np.array([[1, 0, 2], [1, 3, 2]]),
        laws=[VACUUM],
        element_law=np.zeros(2, int),
    )
    kernel = compile_kernel(tmp_path)
    reference = []
    for mode in ["baseline", "reuse", "fused"]:
        with variant(mode, kernel) as times:
            for i in range(2):
                s = Symmetric(p)
                x = s.solve_tangent(
                    np.arange(4.0),
                    np.array([1.0, 2.0]) + i,
                    np.array([0.1, 0.2]),
                    np.arange(8.0).reshape(4, 2),
                )
                if mode == "baseline":
                    reference.append(x)
                else:
                    np.testing.assert_allclose(x, reference[i], atol=1e-12)
        assert times["hits"] == int(mode != "baseline")
    assert not np.allclose(*reference)
