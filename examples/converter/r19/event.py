"""Locate the zero of the B complementarity residual inside the final step."""

import numpy as np
from scipy.optimize import brentq

from .plan import BASE, RATE, STEP, R, read, require, restore


def event(ns):
    data = read(BASE / f"m01-r18/result-{ns}.json")
    hi = data["extinction_ns"]
    initial = next(s for s in data["states"] if s["ns"] == hi - ns)
    model = restore()
    i = np.array(initial["amps"])
    require(i[1] > 0 and i[0] == 0, "path")

    def at(elapsed_ns):
        dt = elapsed_ns * 1e-9
        K = model.curve(
            (hi - ns + elapsed_ns) * 1e-9 * RATE * STEP
        ) + dt * R / 2 * np.eye(4)
        b = np.array(initial["flux"]) + dt * (
            np.array([-297, -297, 293, 293]) - R * i / 2
        )
        x = np.linalg.solve(K[2:, 2:], b[2:])
        require(x.min() > 0 and np.linalg.eigvalsh(K).min() > 1e-6, "conducting")
        return K[:2, 2:] @ x - b[:2]

    require(at(0)[1] < 0 <= at(ns)[1], "unbracketed")
    dt = brentq(lambda t: at(t)[1], 0, ns, xtol=1e-6)
    a, b = at(dt)
    require(a >= 0 and abs(b) < 1e-12, "event")
    return {
        "step_ns": ns,
        "time_ns": hi - ns + dt,
        "residual_wb": b,
        "open_a_margin_wb": a,
    }
