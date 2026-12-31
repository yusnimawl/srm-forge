"""Split a rejected cell with a direct field and clamp the neighboring potentials."""

import numpy as np
from scipy.interpolate import CubicSpline

from ..r31.plan import RATE, STEP, request, require
from ..r35.local import insert
from ..r39.model import hermite


def coordinate(ns):
    return ns * 1e-9 * RATE * STEP


def segment(m, t):
    j = int(np.searchsorted(m.x, t)) - 1
    require(0 <= j < len(m.x) - 1, "cell domain")
    return j


def anchor(m, j, fields):
    """Use only the enclosing interval voltage and the supported left endpoint."""
    a, b = m.x[j : j + 2]
    t, u = [round(q / (1e-9 * RATE * STEP)) for q in (a, b)]
    mid = (t + u) // 2
    require(
        t < mid < u and coordinate(t) == a and coordinate(u) == b, "cell resolution"
    )
    old = next(r for r in fields if r["end"] >= u)
    require(old["start"] <= t, "gate alignment")
    q = {k: old[k] for k in ("duty", "v", "gates")}
    q.update(start=t, end=mid, theta=coordinate(mid))
    return request({"end": t, "psi": m.p(a), "amps": m.u(a)}, q)


def patch(m, j, r):
    """Keep H and its derivative, fixed-current torque and mixed slopes at both joins."""
    a, b = m.x[j : j + 2]
    t = r["theta"]
    require(a < t < b, "order")
    x = np.array([a, t, b])
    c = r["physical"]
    u = np.array([m.u(a), r["amps"], m.u(b)])
    p = np.array([m.p(a), c["psi"], m.p(b)])
    w = np.array([m.w(a), c["coenergy"], m.w(b)])
    h = np.array(c["h"])
    H = CubicSpline(
        x,
        [m.H(a), (h + h.T) / 2, m.H(b)],
        bc_type=((1, m.H(a, 1)), (1, m.H(b, 1))),
        extrapolate=False,
    )

    def slopes(y):
        return m.p(y, 1) - m.H(y) @ m.u(y, 1), m.w(y, 1) - m.p(y) @ m.u(y, 1)

    la, ta = slopes(a)
    lb, tb = slopes(b)
    mix = np.array([la, r["mixed"], lb])
    torque = np.array([ta, c["vw"], tb])
    du = np.diff(u, axis=0) / np.diff(x)[:, None]

    def jet(s):
        return mix[s] + np.einsum("ijk,ik->ij", H(x[s]), du), torque[s] + (
            p[s] * du
        ).sum(axis=1)

    pl, wl = jet(slice(None, -1))
    pr, wr = jet(slice(1, None))
    replacements = (
        hermite(x, u, du, du),
        hermite(x, p, pl, pr),
        hermite(x, w, wl, wr),
        H,
    )
    m.u, m.p, m.w, m.H = [
        insert(old, j, new)
        for old, new in zip((m.u, m.p, m.w, m.H), replacements, strict=True)
    ]
    m.x = m.H.x
    require(min(m.bound()) > 1, "refinement lower bound")
