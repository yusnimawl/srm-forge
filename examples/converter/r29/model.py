"""Attach a new coenergy chart without changing the preceding interval."""

import numpy as np
from scipy.interpolate import CubicSpline

from ..r22.model import Chart, Startup
from ..r28.plan import PREVIOUS, read
from ..r28.rebuild import rows


def boundary(m, i):
    """Re-express the same quadratic at a different center at the right endpoint."""
    t = m.x[-1]
    d = i - m.u(t)
    H = m.H(t)
    p = m.p(t)
    flux = p + H @ d
    return {
        "theta": t,
        "amps": i,
        "h": H,
        "psi": flux,
        "coenergy": m.w(t) + p @ d + d @ H @ d / 2,
        "mixed": m.p(t, 1) + m.H(t, 1) @ d - H @ m.u(t, 1),
        "vw": m.w(t, 1) + m.p(t, 1) @ d + d @ m.H(t, 1) @ d / 2 - flux @ m.u(t, 1),
    }


class Extension(Chart):
    def __init__(self, previous, i, fields):
        super().__init__([boundary(previous, i), *fields])
        self.H = CubicSpline(
            self.x,
            self.H(self.x),
            bc_type=((1, previous.H(self.x[0], 1)), "not-a-knot"),
            extrapolate=False,
        )


def build():
    i = np.array(read(PREVIOUS)["snapshots"][-1]["amps"])
    fields = [
        {**r["physical"], "amps": r["amps"], "theta": r["theta"], "mixed": r["mixed"]}
        for r, _ in rows()
    ]
    return Extension(Startup(), i, fields)
