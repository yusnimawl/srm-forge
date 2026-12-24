"""Prediction only. No time integration or energized trajectory."""

from pathlib import Path

import numpy as np

from ..r13.run import BASE, digest, persist, require, sha
from ..r13.run import PLAN as OLD
from ..r14.bridge import currents
from .patch import STEP, restore

HERE = Path(__file__).parent
PARENT = "0d3ff47a193033670586db28d3894ac839a5af1d"


def probes(m):
    for t in (0.15, 83.4, 121.8, 173.7, 207.85):
        yield "sym-" + str(t), t, np.array([3.0, 4.0, 2.0, 1.0])
    for age in (49.6, 58.0, 71.0, 85.0, 96.0, 105.0):
        t = (75.6 + age) * 1e-6 * 208 * 1896.18
        rhs = (
            np.array(
                [-297 * age, 293 * 49.6 - 297 * (age - 49.6), 293 * age, 293 * age]
            )
            * 1e-6
        )
        x, _, _ = currents(m.curve(t * STEP), rhs)
        yield "age-" + str(age), t, x


def generate():
    m = restore()
    states = []
    for label, t, x in probes(m):
        q = {"label": label, "tick": t, "theta": t * STEP, "amps": x.tolist()}
        p = {**q, **m.state(t, x)}
        states.append(
            {**q, "prediction": p, "sha256": digest(p), "control": None, "grid": 1248}
        )
    return {
        **{
            k: OLD[k]
            for k in ("motor", "case", "limits", "solver", "units", "versions", "scale")
        },
        "model": sha(HERE / "patch.py"),
        "parent": PARENT,
        "revision": "M01-r15",
        "attempts": len(states),
        "states": states,
        "budget_s": 300,
        "identity_j": 1e-6,
        "inputs": {
            f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
            for k in (12, 13, 14)
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
