"""Hermite interpolation in angle of local current derivatives."""

import numpy as np

from ..r5.plan import STEP, require


def interpolate(a, b, t, i):
    require(a["amps"] == b["amps"] and a["tick"] <= t <= b["tick"], "invalid segment")
    dt = b["tick"] - a["tick"]
    s = (t - a["tick"]) / dt
    width = dt * STEP
    d = i - np.array(a["amps"])

    def hermite(key, slope):
        x, y = np.array(a[key]), np.array(b[key])
        m, n = np.array(a[slope]), np.array(b[slope])
        u = (y - x) / width
        c = 3 * u - 2 * m - n
        e = m + n - 2 * u
        return x + width * s * (m + s * (c + s * e)), m + s * (2 * c + 3 * s * e)

    w, theta = hermite("coenergy", "vw")
    p, pt = hermite("psi", "mixed")
    A, B = [(np.array(z["h"]) + np.transpose(z["h"])) / 2 for z in (a, b)]
    H = A + s * (B - A)
    return {
        "joule": w + p @ d + 0.5 * d @ H @ d,
        "psi": p + H @ d,
        "h": H,
        "nm": theta + pt @ d + 0.5 * d @ (B - A) @ d / width,
    }
