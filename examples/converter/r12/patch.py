"""Current-linear mutual response with C1 angular interpolation from stationary variations."""

import numpy as np
from scipy.interpolate import CubicHermiteSpline

from ..r5.plan import SCALE, STEP, UNITS5, require


def reduce_zero(q, r, D):
    require(
        all(q[k] == r[k] for k in ("label", "tick", "theta", "amps"))
        and q["amps"] == [0.0] * 4
        and r["requested"] == q["amps"],
        "request",
    )
    require(
        r["order"] == "ABCD"
        and r["units"] == UNITS5
        and r["status"] == "OK"
        and r["load"] == 1
        and r["residual"] == 0
        and r["delta"] == 0,
        "solve",
    )
    require(
        r["mesh"]["theta"] == q["theta"]
        and r["mesh"]["size"] == [1248, 94231, 188247, 2496],
        "mesh",
    )
    require(
        all(r[k] == 0 for k in ("nm", "vw", "energy", "coenergy"))
        and r["psi"] == [0.0] * 4,
        "not zero",
    )
    h = np.array(r["h"])
    require(
        h.shape == D.shape == (4, 4) and np.isfinite(h).all() and np.isfinite(D).all(),
        "tangent",
    )
    k = SCALE["k"]
    H = k * k * (h + SCALE["end_h"] * np.eye(4))
    require(
        abs(H - H.T).max() <= 1e-11 and np.linalg.eigvalsh(H).min() > 1e-6,
        "magnetic limits",
    )
    return {"tick": q["tick"], "h": (H + H.T) / 2, "slope": -k * k * (D + D.T) / 2}


class Linear:
    def __init__(self, jets):
        self.x = np.array([r["tick"] for r in jets]) * STEP
        self.curve = CubicHermiteSpline(
            self.x,
            [r["h"] for r in jets],
            [r["slope"] for r in jets],
            extrapolate=False,
        )

    def state(self, tick, i):
        x = tick * STEP
        require(
            self.x[0] <= x <= self.x[-1] and i.shape == (4,) and np.isfinite(i).all(),
            "outside patch",
        )
        H = self.curve(x)
        return {
            "joule": 0.5 * i @ H @ i,
            "psi": H @ i,
            "h": H,
            "nm": 0.5 * i @ self.curve(x, 1) @ i,
        }
