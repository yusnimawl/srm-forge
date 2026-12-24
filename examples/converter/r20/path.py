"""Transport the complete local potential along a moving current center."""

import numpy as np
from scipy.interpolate import CubicHermiteSpline, CubicSpline

from ..r15.patch import STEP, restore
from ..r15.run import BASE, read, require, sha


def anchors():
    for k, prefix in [(15, "age-"), (19, "future-")]:
        folder = BASE / f"m01-r{k}"
        for a in read(folder / "ledger.json"):
            label = a["label"]
            if label.startswith(prefix):
                f = folder / (label + ".json")
                c = folder / (label + "-check.json")
                require(sha(f) == a["raw"] and sha(c) == a["comparison"], "anchor")
                d = read(f)
                yield {
                    **read(c)["physical"],
                    "theta": d["theta"],
                    "amps": d["requested"],
                    "mixed": d["mixed"],
                }


class Chart:
    """Absolute FE coenergy. Only the tube and exact unexcited state are supported."""

    def __init__(self, rows):
        def column(key):
            return np.array([r[key] for r in rows])

        self.x = t = column("theta")
        self.u = CubicSpline(t, column("amps"), extrapolate=False)
        h = column("h")
        h = (h + h.transpose(0, 2, 1)) / 2
        self.H = CubicSpline(t, h, extrapolate=False)
        du = self.u(t, 1)
        p = column("psi")
        self.p = CubicHermiteSpline(
            t, p, column("mixed") + np.einsum("nij,nj->ni", h, du), extrapolate=False
        )
        self.w = CubicHermiteSpline(
            t,
            column("coenergy"),
            column("vw") + np.sum(p * du, axis=1),
            extrapolate=False,
        )
        self.zero = restore()

    def state(self, tick, i):
        t = tick * STEP
        require(
            self.x[0] <= t <= self.x[-1] and i.shape == (4,) and np.isfinite(i).all(),
            "domain",
        )
        if not i.any():
            return self.zero.state(tick, i)
        d = i - self.u(t)
        require(np.linalg.norm(d) <= 2.0, "outside local chart")
        H = self.H(t)
        p = self.p(t)
        psi = p + H @ d
        w = self.w(t) + p @ d + d @ H @ d / 2
        torque = (
            self.w(t, 1)
            + self.p(t, 1) @ d
            + d @ self.H(t, 1) @ d / 2
            - psi @ self.u(t, 1)
        )
        require(
            w >= 0
            and i @ psi - w >= 0
            and abs(H - H.T).max() <= 1e-11
            and np.linalg.eigvalsh(H).min() > 1e-6,
            "response",
        )
        return {"joule": w, "psi": psi, "h": H, "nm": torque}

    def bound(self):
        h = self.H
        for a, b in zip(self.x[:-1], self.x[1:], strict=True):
            yield (
                np.linalg.eigvalsh(
                    [
                        h(a),
                        h(a) + (b - a) * h(a, 1) / 3,
                        h(b) - (b - a) * h(b, 1) / 3,
                        h(b),
                    ]
                ).min()
                * 1e6
            )
