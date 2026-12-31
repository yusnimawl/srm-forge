"""Even periodic scalar energy kernel and coupled first and second derivatives."""

from itertools import combinations_with_replacement

import numpy as np
from scipy.linalg import cho_factor, cho_solve

from ..r44.plan import require

FIRST = [(j,) for j in range(4)]
SECOND = list(combinations_with_replacement(range(4), 2))
OPS = [(), *FIRST, *SECOND]
N = len(OPS)
SIZE = N + 5


def gaussian(x, y):
    d = x[:, None, :] - y[None, :, :]
    f = np.exp(-np.sum(d * d, axis=2) / 2)
    z = -d.transpose(2, 0, 1)
    polys = [None, z, z * z - 1, z**3 - 3 * z, z**4 - 6 * z * z + 3]
    cache = {}

    def block(a, b):
        key = tuple(sorted(a + b))
        if key not in cache:
            q = f
            for k in set(key):
                q = q * polys[key.count(k)][k]
            cache[key] = q
        return cache[key]

    return block


def kernel(x, y, width):
    """Group rows by differential operator, then sample. Last column is angle."""
    X, Y = x[:, :4], y[:, :4]
    direct = gaussian(X, Y)
    image = gaussian(X, -Y)
    ox, oy = gaussian(X, np.zeros((1, 4))), gaussian(Y, np.zeros((1, 4)))
    angle = 6 * (x[:, None, 4] - y[None, :, 4])
    c = np.cos(angle)
    w = np.exp((c - 1) / (6 * width) ** 2)
    slope = -np.sin(angle) / (6 * width)
    k = np.empty((SIZE, len(x), SIZE, len(y)))
    for a, A in enumerate(OPS):
        for b, B in enumerate(OPS):
            # Even extension followed by subtraction of the zero excitation mode.
            base = w * (
                ((-1) ** len(B) * direct(A, B) + image(A, B)) / 2
                - ox(A, ()) * oy(B, ()).T
            )
            k[a, :, b, :] = base
            if a < 5:
                k[N + a, :, b, :] = base * slope
            if b < 5:
                k[a, :, N + b, :] = -base * slope
            if a < 5 and b < 5:
                k[N + a, :, N + b, :] = base * (c - slope * slope)
    return k.reshape(SIZE * len(x), -1)


def target(r, stored, scale, width):
    p = r["physical"]
    i = np.array(r["amps"])
    flux = np.array(p["psi"])
    h = np.array(p["h"])
    t = p["vw"]
    mix = np.array(r["mixed"])
    value = p["coenergy"]
    if stored:
        value = i @ flux - value
        h = np.linalg.inv(h)
        i, flux = flux, i
        t, mix = -t, -h @ mix
    return [*(i / scale), r["theta"]], [
        value,
        *(flux * scale),
        *(h[j, k] * scale**2 for j, k in SECOND),
        t * width,
        *(mix * scale * width),
    ]


class Potential:
    def __init__(self, fields, stored, width, check, regularized):
        self.width = width
        self.scale = (0.001 if stored else 1.0) * (100.0 if regularized else 40.0)
        self.stored = stored
        x, y = zip(*(target(r, stored, self.scale, width) for r in fields), strict=True)
        self.x = np.array(x)
        a = kernel(self.x, self.x, width)
        check()
        require(
            np.isfinite(a).all() and np.max(abs(a[:100] - a[:, :100].T)) < 1e-10,
            "kernel",
        )
        a.flat[:: len(a) + 1] += 1e-5 if regularized else 1e-8
        self.coef = cho_solve(cho_factor(a, check_finite=False), np.array(y).T.ravel())
        check()

    def derivatives(self, t, x):
        coords = np.column_stack((x / self.scale, t))
        y = (kernel(coords, self.x, self.width) @ self.coef).reshape(SIZE, -1)
        h = np.empty((len(t), 4, 4))
        for v, (j, k) in zip(y[5:N], SECOND, strict=True):
            h[:, j, k] = h[:, k, j] = v / self.scale**2
        return y[0], y[1:5].T / self.scale, h, y[N] / self.width


def score(model, tests, check):
    """Prescribe actual currents. Initialize any inverse from training linkage only."""
    t = np.array([r["theta"] for r in tests])
    i = np.array([r["amps"] for r in tests])
    if model.stored:
        dist = 1 - np.cos(6 * (t[:, None] - model.x[None, :, 4]))
        x = model.x[dist.argmin(axis=1), :4] * model.scale
    else:
        x = i.copy()
    out = [None] * len(t)
    for _ in range(12):
        ids = np.array([j for j, v in enumerate(out) if v is None], int)
        if not len(ids):
            break
        check()
        energy, p, H, torque = model.derivatives(t[ids], x[ids])
        for j, k in enumerate(ids):
            a = H[j]
            if (
                not np.isfinite(a).all()
                or np.linalg.eigvalsh(a).min() <= 0
                or not 0 <= energy[j] <= p[j] @ x[k]
            ):
                out[k] = {"status": "response"}
                continue
            if model.stored and max(abs(i[k] - p[j])) > 1e-9:
                x[k] += np.linalg.solve(a, i[k] - p[j])
                continue
            if model.stored:
                a = np.linalg.inv(a)
            small = np.linalg.eigvalsh(a).min() * 1e6
            if small <= 1 or np.max(abs(a - a.T)) > 1e-11:
                out[k] = {"status": "matrix"}
                continue
            flux = x[k] if model.stored else p[j]
            nm = -torque[j] if model.stored else torque[j]
            err = max(abs(flux - tests[k]["psi"])) * 1000
            watts = abs(nm - tests[k]["physical"]["nm"]) * 18961.8 * np.pi / 30
            out[k] = {
                "status": "within" if err <= 1 and watts <= 250 else "miss",
                "mWb": err,
                "W": watts,
                "min_uH": small,
            }
    return [v or {"status": "iteration"} for v in out]
