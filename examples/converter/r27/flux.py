"""Magnetostatic solve with a nonnegative current and prescribed circuit linkage."""

import numpy as np

from ..r5.plan import SCALE, require
from ..r26.cholesky import Symmetric

END = SCALE["k"] ** 2 * SCALE["end_h"]


def eliminate(target, core, series):
    """Exact complementary pair i >= 0, core + series*i - target >= 0."""
    require(
        series > 0
        and np.isfinite(series)
        and np.isfinite(target).all()
        and np.isfinite(core).all(),
        "linkage",
    )
    delta = target - core
    active = delta > 0
    i = np.zeros_like(delta, dtype=float)
    i[active] = delta[active] / series
    return i, active


def step(response, F, depth, series):
    """Solve the positive rank update using only a small conducting block."""
    y, V = response[:, 0], response[:, 1:]
    H = depth * F.T @ V + series * np.eye(len(V.T))
    if len(H) == 0:
        return y
    require(
        np.max(abs(H - H.T)) <= 1e-11 and np.linalg.eigvalsh(H).min() > 1e-6,
        "Schur block",
    )
    return y - V @ np.linalg.solve(H, depth * F.T @ y)


class FluxSystem(Symmetric):
    def __init__(self, p, target, extra):
        super().__init__(p)
        require(
            SCALE["s"] == 1 and np.shape(target) == (4,) and extra >= 0, "configuration"
        )
        self.series = END + extra
        self.target = np.asarray(target, float)
        loads = []
        for e in np.eye(4):
            density = p.with_currents(e).current_density()
            loads.append(
                np.bincount(
                    self.tri.ravel(),
                    weights=np.repeat(self.area * density / 3, 3),
                    minlength=self.n,
                )
            )
        self.F = SCALE["k"] * np.column_stack(loads)

    def pair(self, a):
        core = self.problem.depth * (self.F.T @ a)
        i, active = eliminate(self.target, core, self.series)
        return core, i, active

    def residual(self, a, f):
        _, i, _ = self.pair(a)
        return super().residual(a, self.F @ i)

    def solve_tangent(self, a, nu, dnu, rhs):
        _, _, active = self.pair(a)
        F = self.F[:, active]
        x = super().solve_tangent(a, nu, dnu, np.column_stack((rhs, F)))
        return step(x, F, self.problem.depth, self.series)


def invert(p, target, extra=0.0, initial=None):
    from srmcore.solvers.ngsolve_adapter import _newton
    from srmcore.solvers.settings import NewtonSettings

    s = FluxSystem(p, target, extra)
    cfg = NewtonSettings()
    a0 = np.zeros(s.n) if initial is None else initial
    require(a0.shape == (s.n,) and np.isfinite(a0).all(), "initial")
    source = s.F @ s.pair(np.zeros(s.n))[1]
    require(np.linalg.norm(source[s.free]) > 0, "use analytic all-blocked equilibrium")
    out = _newton(s, source, a0, cfg, 1.0, cfg.max_iterations)
    core, i, active = s.pair(out.a)
    flux = core + END * i
    gap = flux + extra * i - target
    residual, _, _ = s.residual(out.a, source)
    rel = np.linalg.norm(residual[s.free]) / np.linalg.norm((s.F @ i)[s.free])
    require(
        out.converged
        and rel <= 1e-8
        and out.delta <= 1e-8
        and np.all(gap >= -1e-13)
        and abs(gap[active]).max(initial=0) < 1e-12,
        "flux solve",
    )
    return out.a, {
        "amps": i,
        "active": active,
        "psi": flux,
        "gap": gap,
        "iterations": out.iterations,
        "field_residual": rel,
        "delta": out.delta,
    }
