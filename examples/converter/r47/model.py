"""Gate-aligned coenergy extended from the unexcited magnetic state."""

import numpy as np
from scipy.interpolate import CubicSpline

from ..r20.path import Chart, restore
from ..r31.plan import RATE, STEP, require
from ..r39.model import hermite
from .plan import ON, START, digest


class Local(Chart):
    def state(self, tick, i):
        t = tick * STEP
        require(
            self.x[0] <= t <= self.x[-1] and np.linalg.norm(i - self.u(t)) <= 1.27,
            "radius",
        )
        return super().state(tick, i)


def chart(fields):
    zero = restore()
    i = np.zeros(4)
    samples = []
    for ns in (START, ON):
        t = ns * 1e-9 * RATE * STEP
        samples.append(
            {
                "theta": t,
                "amps": i,
                "psi": i,
                "h": zero.curve(t),
                "mixed": i,
                "coenergy": 0.0,
                "vw": 0.0,
            }
        )
    samples.extend(
        {**r["physical"], "amps": r["amps"], "mixed": r["mixed"], "theta": r["theta"]}
        for r in fields
    )
    m = Local(samples)
    m.H = CubicSpline(
        m.x,
        m.H(m.x),
        bc_type=((1, zero.curve(m.x[0], 1)), "not-a-knot"),
        extrapolate=False,
    )
    x = m.x
    u = np.array([q["amps"] for q in samples])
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
        if j == 0:
            continue
        t = (a + b) / 2
        i = m.u(t)
        k = np.argmax(i)
        i[k] += (-1) ** j * (0.02 if b - a < 0.003 else 0.45)
        require(i.min() >= 0, "probe")
        yield f"p{j:02}", t / STEP, i


def freeze(m):
    require(min(m.bound()) > 1, "response bound")
    probes = []
    for name, tick, i in vectors(m):
        q = {
            "label": name,
            "tick": float(tick),
            "amps": i.tolist(),
            "theta": float(tick * STEP),
        }
        p = {**q, **m.state(tick, i)}
        probes.append({**q, "control": None, "prediction": p, "sha256": digest(p)})
    require(len(probes) == len(m.x) - 2, "coverage")
    return probes
