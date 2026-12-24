"""Exploit signed rotation and reflection of the zero-current response."""

import numpy as np

from ..r12.rebuild import STEP, Linear
from ..r12.rebuild import restore as sector

SHIFT = np.diag([1, -1, 1, 1]) @ np.eye(4)[[3, 0, 1, 2]]
REFLECT = np.diag([1, -1, 1, 1]) @ np.eye(4)[[2, 1, 0, 3]]


def transformed(row, matrix, tick, reverse=False):
    return {
        "tick": tick,
        "h": matrix @ row["h"] @ matrix.T,
        "slope": (-1 if reverse else 1) * matrix @ row["slope"] @ matrix.T,
    }


def restore():
    m = sector()
    rows = [
        {"tick": round(x / STEP), "h": m.curve(x), "slope": m.curve(x, 1)} for x in m.x
    ]
    sector_rows = rows + [
        transformed(r, REFLECT, 104 - r["tick"], True)
        for r in reversed(rows)
        if 32 < r["tick"] < 50
    ]
    return Linear(
        [
            transformed(r, np.linalg.matrix_power(SHIFT, k), r["tick"] + 52 * k)
            for k in range(-1, 5)
            for r in sector_rows
        ]
    )
