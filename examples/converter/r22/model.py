"""A C1 startup potential connected to the signed zero-current response."""

import numpy as np
from scipy.interpolate import CubicSpline

from ..r20.path import BASE, STEP, Chart, anchors, read, require, restore, sha


def load(k, label):
    f = BASE / f"m01-r{k}"
    record = next(r for r in read(f / "ledger.json") if r["label"] == label)
    p = f / (label + ".json")
    c = f / (label + "-check.json")
    require(sha(p) == record["raw"] and sha(c) == record["comparison"], "record")
    raw = read(p)
    return {
        **read(c)["physical"],
        "theta": raw["theta"],
        "amps": raw["requested"],
        "mixed": raw.get("mixed"),
    }


def knots():
    z = restore()
    for j in range(3):
        a = load(13, f"p0-{j}")
        t = a["theta"]
        i = np.array(a["amps"])
        # The first fields lack the mixed derivative. Use the signed
        # low-current angular slope at fixed current as its approximation.
        a["mixed"] = z.curve(t, 1) @ i
        if j == 0:
            H = z.curve(t)
            a.update(h=H, psi=H @ i, coenergy=i @ H @ i / 2, vw=i @ a["mixed"] / 2)
        yield a
    yield from list(anchors())[:-2]
    yield load(21, "shift-216")
    yield load(21, "shift-225")


class Startup(Chart):
    def __init__(self):
        super().__init__(list(knots()))
        self.H = CubicSpline(
            self.x,
            self.H(self.x),
            bc_type=((1, self.zero.curve(self.x[0], 1)), "not-a-knot"),
            extrapolate=False,
        )

    def state(self, tick, i):
        if tick * STEP < self.x[0]:
            require(29.8 <= tick and np.linalg.norm(i) <= 3.2, "first pulse")
            return self.zero.state(tick, i)
        return super().state(tick, i)
