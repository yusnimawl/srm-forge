"""Saved nonlinear self coenergy with two signed mutual hypotheses."""

import numpy as np
from scipy.interpolate import CubicSpline

from ..r5.plan import require
from ..r15.patch import STEP


class Table:
    def __init__(self, psi, di):
        require(np.isfinite(psi).all() and np.all(psi[:, 0] == 0) and di > 0, "map")
        self.x = np.arange(psi.shape[1]) * di
        self.angle = CubicSpline(
            np.linspace(0, 208 * STEP, len(psi) + 1),
            np.vstack((psi, psi[0])),
            bc_type="periodic",
        )

    def coefficients(self, t, i):
        require(i.shape == (4,) and i.min() >= 0 and i.max() <= self.x[-1], "current")
        theta = (t - 52 * np.arange(4)) * STEP
        # Interpolation and integration are linear, so angle derivatives commute.
        a = CubicSpline(
            self.x,
            np.stack([self.angle(theta, k) for k in (0, 1)]).transpose(2, 1, 0),
            bc_type="natural",
            extrapolate=False,
        )
        both = []
        for j, u in enumerate(i):
            both.append([a.integrate(0, u)[j], *[a(u, k)[j] for k in (0, 1, 2)]])
        return np.array(both)


def state(m, t, i, values, method):
    """Mutual coenergy is f-transpose M f / 2, M has zero diagonal."""
    H, D = [m.curve(t * STEP, k) for k in (0, 1)]
    L, slope = np.diag(H), np.diag(D)
    M = H - np.diag(L)
    dM = D - np.diag(slope)
    w, p, h, dh = values[:, :, 0].T
    dw, dp = values[:, :2, 1].T
    if method == "current":
        f, b, c, g = i, np.ones(4), np.zeros(4), np.zeros(4)
    elif method == "flux":
        f, b, c = p / L, h / L, dh / L
        g = (dp - f * slope) / L
    else:
        raise ValueError(method)
    r = M @ f
    return {
        "joule": w.sum() + 0.5 * f @ r,
        "psi": p + b * r,
        "h": np.diag(h + c * r) + b[:, None] * M * b[None, :],
        "nm": dw.sum() + g @ r + 0.5 * f @ dM @ f,
    }
