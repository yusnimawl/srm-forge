"""Isolated, single-worker P1 benchmark. Never reuse numerical factors."""

import ctypes
import subprocess
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import numpy as np

from ..r26.cholesky import Symmetric
from ..r48.plan import require


def compile_kernel(folder):
    lib = folder / "assemble.so"
    subprocess.run(
        [
            "gcc",
            "-std=c11",
            "-O3",
            "-ffp-contract=off",
            "-fPIC",
            "-shared",
            str(Path(__file__).with_name("assemble.c")),
            "-o",
            str(lib),
        ],
        check=True,
    )
    f = ctypes.CDLL(str(lib)).assemble
    index = np.ctypeslib.ndpointer(dtype=np.int64, flags="C_CONTIGUOUS")
    real = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    f.argtypes = [ctypes.c_int64, index, index, *[real] * 6]
    f.restype = None
    return f


def same(layout, tri, free, n):
    return (
        layout is not None
        and layout[0] == n
        and np.array_equal(layout[1], tri)
        and np.array_equal(layout[2], free)
    )


def fused(s, a, nu, dnu, rhs):
    from cvxopt import cholmod, matrix

    values = np.zeros(len(s.mat.row) + 1)
    require(
        a.shape == (s.n,) and nu.shape == dnu.shape == s.area.shape, "kernel shapes"
    )
    s.kernel(
        len(s.area),
        s.indices,
        s.positions,
        s.g,
        np.ascontiguousarray(a),
        s.area,
        nu,
        dnu,
        values,
    )
    s.K.V = matrix(values[:-1])
    cholmod.numeric(s.K, s.factor)
    b = matrix(rhs[s.free])
    cholmod.solve(s.factor, b)
    out = np.zeros_like(rhs)
    out[s.free] = np.asarray(b).reshape(rhs[s.free].shape)
    return out


@contextmanager
def variant(mode, kernel):
    from cvxopt import cholmod

    original = Symmetric.__init__
    layout = None
    times = Counter()

    def init(s, p):
        nonlocal layout
        start = perf_counter()
        free = np.setdiff1d(np.arange(len(p.nodes)), p.dirichlet_nodes)
        if mode != "baseline" and same(layout, p.triangles, free, len(p.nodes)):
            _, _, _, mat, factor = layout
            # Reuse only CSC ordering + symbolic analysis. Each call to solve
            # still overwrites all entries and calls numeric before solve.
            with (
                patch(
                    "examples.converter.r26.cholesky.TriangleMatrix", return_value=mat
                ),
                patch.object(cholmod, "symbolic", return_value=factor),
            ):
                original(s, p)
            times["hits"] += 1
        else:
            original(s, p)
            layout = (s.n, s.tri.copy(), s.free.copy(), s.mat, s.factor)
            times["misses"] += 1
        if mode == "fused":
            s.kernel = kernel
            s.indices = np.ascontiguousarray(s.tri, dtype=np.int64)
            s.positions = np.ascontiguousarray(s.mat.pos, dtype=np.int64)
            require(
                s.indices.shape == (len(s.area), 3)
                and s.positions.size == len(s.area) * 6
                and s.indices.min() >= 0
                and s.indices.max() < s.n
                and s.positions.min() >= 0
                and s.positions.max() <= len(s.mat.row)
                and s.g.shape == (len(s.area), 3, 2),
                "pattern",
            )
        times["setup_s"] += perf_counter() - start

    def timed(f, key):
        def measure(*args, **kwargs):
            start = perf_counter()
            try:
                return f(*args, **kwargs)
            finally:
                times[key] += perf_counter() - start

        return measure

    with (
        patch.object(Symmetric, "__init__", init),
        patch.object(
            Symmetric,
            "solve_tangent",
            timed(fused if mode == "fused" else Symmetric.solve_tangent, "tangent_s"),
        ),
        patch.object(Symmetric, "residual", timed(Symmetric.residual, "residual_s")),
        patch.object(cholmod, "numeric", timed(cholmod.numeric, "numeric_s")),
        patch.object(cholmod, "symbolic", timed(cholmod.symbolic, "symbolic_s")),
        patch.object(cholmod, "solve", timed(cholmod.solve, "backsolve_s")),
    ):
        yield times
