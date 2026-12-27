"""Replace a single interval using direct fields. Preserve neighbor coefficients."""

import numpy as np
from scipy.interpolate import CubicHermiteSpline, CubicSpline, PPoly

from ..r32.probes import chart
from ..r34.plan import BASE, read, require, sha


def insert(old, j, new):
    require(old.x[j] == new.x[0] and old.x[j + 1] == new.x[-1], "patch span")
    c = np.concatenate([old.c[:, :j], new.c, old.c[:, j + 1 :]], axis=1)
    x = np.concatenate([old.x[:j], new.x, old.x[j + 2 :]])
    return PPoly(c, x, extrapolate=False)


def build():
    m = chart()
    base = BASE / "m01-r34"
    table = read(base / "manifest.json")["artifacts"]
    rows = []
    for label in ("flank627000", "rejected", "flank630600"):
        r = base / (label + ".json")
        c = base / (label + "-check.json")
        require(sha(r) == table[r.name] and sha(c) == table[c.name], "record")
        d = read(r)
        rows.append(
            {
                **read(c)["physical"],
                "theta": d["theta"],
                "amps": d["requested"],
                "mixed": d["mixed"],
            }
        )
    j = np.searchsorted(m.x, rows[0]["theta"]) - 1
    a, b = m.x[j : j + 2]
    xs = np.array([a, *[r["theta"] for r in rows], b])
    require((np.diff(xs) > 0).all(), "patch order")

    def spline(old, values):
        return CubicSpline(
            xs,
            [old(a), *values, old(b)],
            bc_type=((1, old(a, 1)), (1, old(b, 1))),
            extrapolate=False,
        )

    u = spline(m.u, [r["amps"] for r in rows])
    H = spline(m.H, [(np.array(r["h"]) + np.transpose(r["h"])) / 2 for r in rows])

    def hermite(old, key, slopes):
        return CubicHermiteSpline(
            xs,
            [old(a), *[r[key] for r in rows], old(b)],
            [old(a, 1), *slopes, old(b, 1)],
            extrapolate=False,
        )

    p = hermite(
        m.p,
        "psi",
        [r["mixed"] + H(t) @ u(t, 1) for t, r in zip(xs[1:-1], rows, strict=True)],
    )
    w = hermite(
        m.w,
        "coenergy",
        [r["vw"] + p(t) @ u(t, 1) for t, r in zip(xs[1:-1], rows, strict=True)],
    )
    m.u, m.H, m.p, m.w = [
        insert(old, j, new)
        for old, new in zip((m.u, m.H, m.p, m.w), (u, H, p, w), strict=True)
    ]
    m.x = m.u.x
    return m, j
