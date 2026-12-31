"""Bisect coarse placement cells containing a phase becoming nonconducting."""

import numpy as np

from ..r48 import refine
from ..r48.plan import require
from ..r54 import pilot as old


def cuts(times, i):
    require(i.shape == (len(times), 4) and np.all(np.diff(times) > 0), "time grid")
    zero = (i[:-1] > 1e-8) & (abs(i[1:]) <= 1e-8)
    return np.flatnonzero((np.diff(times) > 5000) & zero.any(axis=1))


def resolve(ctx, folder, m, guide, check):
    times = np.rint(m.x * 1e9 / (refine.RATE * refine.STEP)).astype(int)
    selected = cuts(times, m.u(m.x))
    if not len(selected):
        return m
    path = folder / "extinction"
    path.mkdir(exist_ok=True)
    touched = []
    for j in reversed(selected):
        check()
        t, u = map(int, times[j : j + 2])
        gates = guide[t // 50]
        require(np.all(guide[t // 50 : (u + 49) // 50] == gates), "edge inside split")
        q = {
            "start": t,
            "end": u,
            "gates": gates.tolist(),
            "v": np.choose(gates, [-297, -2, 0, 293]).tolist(),
            "duty": np.choose(gates, [-1, 0, 0, 1]).tolist(),
        }
        key = refine.anchor(m, j, [q])
        r = old.direct(ctx, path, key)
        touched.append(tuple(m.x[j : j + 2]))
        refine.patch(m, j, r)
    probes = [
        q
        for q in old.model.freeze(m)
        if any(a < q["tick"] * refine.STEP < b for a, b in touched)
    ]
    require(len(probes) == 2 * len(touched), "child count")
    require(not old.validate(ctx, path, probes, check), "extinction validation")
    return m
