"""Gate-aligned current chords with continuous fixed-current energy derivatives."""

import numpy as np
from scipy.interpolate import PPoly

from ..r29.model import Extension
from ..r35.local import build
from ..r37.plan import PREVIOUS, STEP, read, require
from ..r37.rebuild import rows


def hermite(x, y, left, right):
    """Separate angular slopes on either side of a command boundary."""
    h = np.diff(x).reshape((-1,) + (1,) * (y.ndim - 1))
    secant = np.diff(y, axis=0) / h
    return PPoly(
        np.stack(
            [
                (left + right - 2 * secant) / (h * h),
                (3 * secant - 2 * left - right) / h,
                left,
                y[:-1],
            ]
        ),
        x,
        extrapolate=False,
    )


def chart(chords=True):
    samples = [
        {**r["physical"], "amps": r["amps"], "mixed": r["mixed"], "theta": r["theta"]}
        for r, _ in rows()
    ]
    i = np.array(read(PREVIOUS)["snapshots"][-1]["amps"])
    m = Extension(build()[0], i, samples)
    if not chords:
        return m
    x = m.x
    u = np.array([i, *[q["amps"] for q in samples]])
    du = m.u(x, 1)
    p = m.p(x)
    mixed = m.p(x, 1) - np.einsum("nij,nj->ni", m.H(x), du)
    torque = m.w(x, 1) - np.sum(p * du, axis=1)
    slope = np.diff(u, axis=0) / np.diff(x)[:, None]

    def slopes(s):
        return (
            mixed[s] + np.einsum("nij,nj->ni", m.H(x[s]), slope),
            torque[s] + np.sum(p[s] * slope, axis=1),
        )

    pl, wl = slopes(slice(None, -1))
    pr, wr = slopes(slice(1, None))
    m.u = hermite(x, u, slope, slope)
    m.p = hermite(x, p, pl, pr)
    m.w = hermite(x, m.w(x), wl, wr)
    return m


def vectors(m):
    for j, (a, b) in enumerate(zip(m.x[:-1], m.x[1:], strict=True)):
        t = (a + b) / 2
        i = m.u(t)
        k = np.argmax(i)
        i[k] += (-1) ** j * (0.02 if b - a < 0.003 else 0.45)
        require(i.min() >= 0, "probe")
        yield f"p{j:02}", t / STEP, i
