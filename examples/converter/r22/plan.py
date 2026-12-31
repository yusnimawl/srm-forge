"""Fresh static interpolation and displaced current tests across the revised path."""

from pathlib import Path

import numpy as np

from ..r15.run import ROOT, digest, persist
from ..r18.run import RATE
from ..r20.plan import PLAN as OLD
from .model import BASE, STEP, Startup, read, require, sha

PARENT = "22e6341f53fa54489eca39d8843eb05cb7c96eca"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r22"


def probes(m):
    for j, us in enumerate(
        (
            80.45,
            80.75,
            90.0,
            109.0,
            122.7,
            128.0,
            155.0,
            171.45,
            194.0,
            211.8,
            217.2,
            221.95,
            224.8,
        )
    ):
        t = us * 1e-6 * RATE
        if j == 0:
            i = np.array([0.0, 0.35, 1.77, 2.31])
        else:
            i = m.u(t * STEP)
            i[1] = 0.0 if us >= 171 else i[1]
            i[2] += (0.08 if j % 2 else -0.11) if us < 155 else -0.27
            i[3] += (
                (0.15 if j % 2 else -0.15) if us < 155 else (-0.55 if j % 2 else 0.55)
            )
        require(i.min() >= 0, "probe current")
        yield f"p{j:02}", t, i


def generate():
    m = Startup()
    require(min(m.bound()) > 1, "tangent bound")
    states = []
    for label, t, i in probes(m):
        q = {
            "label": label,
            "tick": float(t),
            "theta": float(t * STEP),
            "amps": i.tolist(),
        }
        p = {**q, **m.state(t, i)}
        states.append(
            {**q, "control": None, "grid": 1248, "prediction": p, "sha256": digest(p)}
        )
    return {
        **{
            k: OLD[k]
            for k in ("motor", "case", "limits", "solver", "units", "versions", "scale")
        },
        "revision": "M01-r22",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "model": sha(HERE / "model.py"),
        "identity_j": 1e-6,
        "budget_s": 275,
        "inputs": {
            f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
            for k in (13, 15, 19, 20, 21)
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())

PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
