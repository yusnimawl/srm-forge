"""Enclose model torque between fields along the straight current chord."""

import math

import numpy as np
from numpy.polynomial import Polynomial


def controls(m, j, i0, i1):
    # Parameter z moves from 0 to 1 over one mechanical interval.
    width = m.x[j + 1] - m.x[j]

    def component(s, *idx):
        c = s.c[(slice(None), j, *idx)][::-1]
        return Polynomial(c * width ** np.arange(len(c)))

    w = component(m.w)
    p = [component(m.p, k) for k in range(4)]
    u = [component(m.u, k) for k in range(4)]
    H = [[component(m.H, k, l) for l in range(4)] for k in range(4)]
    d = [Polynomial([x, y - x]) - v for x, y, v in zip(i0, i1, u, strict=True)]
    # Fixed-current derivative before substitution along the chord.
    torque = w.deriv()
    for k in range(4):
        flux = p[k] + sum(H[k][l] * d[l] for l in range(4))
        torque += p[k].deriv() * d[k] - flux * u[k].deriv()
        torque += sum(d[k] * H[k][l].deriv() * d[l] for l in range(4)) / 2
    a = (torque / width).coef
    n = len(a) - 1
    return np.array(
        [
            sum(a[k] * math.comb(i, k) / math.comb(n, k) for k in range(i + 1))
            for i in range(n + 1)
        ]
    )
