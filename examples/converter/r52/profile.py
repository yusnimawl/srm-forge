"""Isolated follow-up. Retain the r51 gates on every static pair."""

import ctypes
import subprocess
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np

from srmcore.materials.bh import B_SMALL, BHCurve
from srmcore.materials.laws import LinearLaw
from srmcore.model.constants import MU0

from ..r26.cholesky import Symmetric
from ..r48.plan import read, require
from ..r51 import benchmark
from ..r51.fast import variant
from ..r51.guard import guarded

PIN = Path(__file__).with_name("controls.json")


def compile_residual(folder):
    binary = folder / "residual.so"
    subprocess.run(
        [
            "gcc",
            "-std=c11",
            "-O3",
            "-ffp-contract=off",
            "-fPIC",
            "-shared",
            str(PIN.with_name("residual.c")),
            "-lm",
            "-o",
            str(binary),
        ],
        check=True,
    )
    lib = ctypes.CDLL(str(binary))
    index = np.ctypeslib.ndpointer(dtype=np.int64, flags="C_CONTIGUOUS")
    real = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    for f, n, m in [(lib.norm2, 1, 4), (lib.scatter, 1, 4), (lib.evaluate, 2, 6)]:
        f.argtypes = [ctypes.c_int64] * n + [index] + [real] * m
        f.restype = None
    return lib


def evaluate(lib, law, idx, b2, nu, dnu):
    if isinstance(law, LinearLaw):
        nu[idx] = law.nu
        dnu[idx] = 0
    else:
        require(isinstance(law, BHCurve), "unknown material law")
        knots = law._spline.x
        coef = np.ascontiguousarray(law._spline.c.T)
        require(
            knots.ndim == 1
            and knots.size >= 2
            and knots[-1] == law.bn
            and coef.shape == (len(knots) - 1, 4),
            "knots",
        )
        par = np.array([B_SMALL, law.nu0, MU0, law.k, law.gap, law.hn, law.s])
        lib.evaluate(len(idx), len(coef), idx, b2, knots, coef, par, nu, dnu)


def optimized(lib):
    def residual(s, a, f):
        n = len(s.area)
        require(
            a.shape == f.shape == (s.n,) and s.problem.element_law.shape == (n,),
            "residual inputs",
        )
        b2 = np.empty(n)
        grad = np.empty((n, 3))
        nu = np.empty(n)
        dnu = np.empty(n)
        lib.norm2(n, s.indices, s.g, np.ascontiguousarray(a), b2, grad)
        require(sum(len(idx) for _, idx in s.groups) == n, "material coverage")
        for law, idx in s.groups:
            evaluate(lib, law, idx, b2, nu, dnu)
        r = np.zeros_like(a)
        lib.scatter(n, s.indices, grad, s.area, nu, r)
        return r - f, nu, dnu

    return residual


def register():
    return benchmark.register(
        (1, 3, 6, 8, 11, 13, 16, 18, 21, 24, 30, 32), ("baseline", "combined")
    )


def run(session):
    lib = compile_residual(session)

    @contextmanager
    def compare(mode, kernel):
        if mode == "combined":
            with (
                patch.object(Symmetric, "residual", optimized(lib)),
                variant("fused", kernel) as times,
            ):
                yield times
        else:
            with variant(mode, kernel) as times:
                yield times

    benchmark.measure(session, read(PIN), register(), compare)


if __name__ == "__main__":
    guarded("profile", 600, run)
