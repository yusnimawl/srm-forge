"""Saved-data diagnostics only. Never supply the bridge with an extrapolated state."""

from itertools import combinations

import numpy as np

from ..r29.model import Extension
from ..r43.surface import dual, endpoint, evaluate, models
from ..r44.plan import PREVIOUS, read, require
from ..r44.rebuild import rows

PITCH = np.pi / 3


def split():
    a, b = models()
    i = np.array(read(PREVIOUS)["snapshots"][-1]["amps"])
    train = []
    tests = []
    for r, _ in rows():
        if r["theta"] < b.x[-1] + PITCH:
            train.append(
                {
                    **r["physical"],
                    "amps": r["amps"],
                    "theta": r["theta"],
                    "mixed": r["mixed"],
                }
            )
        else:
            tests.append(r)
    c = Extension(b, i, train)
    paths = [(a, -PITCH), (b, 0), (c, PITCH)]
    for r in tests:
        t = r["theta"] - 2 * PITCH
        if all(m.x[0] <= t + offset <= m.x[-1] for m, offset in paths):
            yield (
                r,
                tuple(endpoint(m, t + offset) for m, offset in paths),
                tuple(endpoint(m, t + offset, 1e-20) for m, offset in paths),
            )


def blend(ends, x):
    """Differentiate the normalized inverse fourth power weights twice."""
    u, w, p, h = map(np.stack, zip(*ends, strict=True))
    d = x - u
    s = (d * d).sum(axis=1)
    if np.min(s.real) < 1e-24:
        j = np.argmin(s.real)
        return w[j], p[j], h[j]
    weight = s**-2
    weight /= weight.sum()
    g = -4 * d / s[:, None]
    G = 1.5 * g[:, :, None] * g[:, None, :] - 4 * np.eye(4) / s[:, None, None]
    y = p + np.einsum("nij,nj->ni", h, d)
    v = w + 0.5 * ((p + y) * d).sum(axis=1)
    f = weight @ v
    grad = weight @ (y + (v - f)[:, None] * g)
    cross = g[:, :, None] * (y - grad)[:, None, :]
    return (
        f,
        grad,
        np.einsum(
            "i,ijk->jk",
            weight,
            h + (v - f)[:, None, None] * G + cross + cross.transpose(0, 2, 1),
        ),
    )


def segment(ends, x):
    value = evaluate(*ends, x)
    if not isinstance(value, tuple):
        return (value,)
    f, p, H, s = value
    require(0 <= s.real <= 1, "projection")
    return f, p, H


def closest(ends, i):
    eligible = []
    for a, b in combinations(range(len(ends)), 2):
        d = ends[b][0] - ends[a][0]
        z = i - ends[a][0]
        s = z @ d / (d @ d)
        if 0 <= s <= 1:
            eligible.append((np.linalg.norm(z - s * d), a, b))
    return min(eligible) if eligible else None


def predict(ends, jets, i, stored, method):
    if stored:
        ends = tuple(map(dual, ends))
        jets = tuple(map(dual, jets))
        k = np.argmin([np.linalg.norm(e[2] - i) for e in ends])
        u, _, j, h = ends[k]
        x = u + np.linalg.solve(h, i - j)
    else:
        x = i
    for _ in range(12):
        w, p, H = method(ends, x)
        require(
            np.isfinite(H).all()
            and np.linalg.eigvalsh(H).min() > 0
            and w >= 0
            and x @ p >= w,
            "response",
        )
        if not stored or max(abs(i - p)) < 1e-10:
            A = np.linalg.inv(H) if stored else H
            require(
                np.linalg.eigvalsh(A).min() > 1e-6 and np.max(abs(A - A.T)) <= 1e-11,
                "matrix",
            )
            torque = method(jets, x)[0].imag / 1e-20
            return (x, -torque) if stored else (p, torque)
        x = x + np.linalg.solve(H, i - p)
    raise ValueError("iteration")


def compare(r, ends, jets):
    i = np.array(r["amps"])
    row = {"us": r["end"] / 1000}
    for n in (2, 3):
        row[f"near{n}_A"] = min(np.linalg.norm(i - u[0]) for u in ends[:n])
        hit = closest(ends[:n], i)
        row[f"pair{n}"] = None if not hit else f"{hit[1] + 1}-{hit[2] + 1}"
        row[f"line{n}_A"] = None if not hit else hit[0]
        for method in (segment, blend):
            for stored in (False, True):
                key = f"{method.__name__}{n}_{'stored' if stored else 'co'}"
                watts = mwb = None
                status = "outside"
                if hit or method == blend:
                    ix = range(n) if method == blend else hit[1:]
                    try:
                        p, t = predict(
                            tuple(ends[j] for j in ix),
                            tuple(jets[j] for j in ix),
                            i,
                            stored,
                            method,
                        )
                    except ValueError as err:
                        status = str(err)
                    else:
                        watts = abs(t - r["physical"]["nm"]) * 18961.8 * np.pi / 30
                        mwb = max(abs(p - r["psi"])) * 1000
                        status = "within" if watts <= 250 and mwb <= 1 else "miss"
                row.update({key: status, key + "_W": watts, key + "_mWb": mwb})
    return row
