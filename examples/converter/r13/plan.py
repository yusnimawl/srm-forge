"""Select static probes by ideal volt-seconds, without a switched trajectory."""

from pathlib import Path

import numpy as np

from ..r12.rebuild import STEP, restore
from ..r12.run import BASE, digest, persist, require, sha
from ..r12.run import PLAN as OLD

PARENT = "9c6c56fa03288b72275e9efece4c9c441025cf87"
HERE = Path(__file__).parent


def requests(m):
    for offset in (0.0, 0.25, 0.5, 0.75):
        sample = ((0.5 - offset) % 1) / 20000
        turns = np.floor(sample * 18961.8 / 60 * 4096) / 4096
        theta = (turns * 6 - np.arange(4) / 4) % 1 * 60
        active = np.flatnonzero((theta >= 17.5) & (theta < 48.166666666666664))
        for j, us in enumerate((5.0, 24.0, 45.0)):
            tick = (sample + 50.6e-6 + us * 1e-6) * 1896.18 * 208
            h = m.curve(tick * STEP)
            i = np.zeros(4)
            i[active] = np.linalg.solve(
                h[np.ix_(active, active)], np.full(len(active), 293 * us * 1e-6)
            )
            require(i.min() >= 0 and 20 <= tick <= 54, "invalid probe")
            yield {
                "tick": float(tick),
                "theta": float(tick * STEP),
                "amps": i.tolist(),
                "label": f"p{int(offset * 4)}-{j}",
            }


def generate():
    m = restore()
    states = []
    for q in requests(m):
        p = {**q, **m.state(q["tick"], np.array(q["amps"]))}
        states.append(
            {**q, "prediction": p, "sha256": digest(p), "control": None, "grid": 1248}
        )
    return {
        **{
            k: OLD[k]
            for k in (
                "motor",
                "case",
                "limits",
                "solver",
                "units",
                "versions",
                "scale",
                "model",
            )
        },
        "revision": "M01-r13",
        "parent": PARENT,
        "attempts": 12,
        "budget_s": 360,
        "states": states,
        "identity_j": 1e-6,
        "inputs": {"m01-r12/manifest.json": sha(BASE / "m01-r12/manifest.json")},
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
