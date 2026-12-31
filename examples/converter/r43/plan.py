"""Freeze paired energy predictions between two disjoint paths."""

from pathlib import Path

import numpy as np

from ..r37.plan import BASE, RATE, ROOT, STEP, digest, persist, read, require, sha
from ..r37.plan import PLAN as OLD
from .surface import inverse, models, screen, state

PARENT = "bae1f5e49cc110752260aa3229cbca283dae1284"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r43"


def generate():
    pair = models()
    samples = list(screen(pair))
    require(all(a[1] > 1 and min(a[3:]) > 0 for a in samples), "screen")
    states = []
    for j, us in enumerate(
        (842, 886, 929, 971, 1017, 1061, 1105, 1149, 1192, 1233, 1279, 1324.5)
    ):
        tick = us * 1e-6 * RATE
        t = tick * STEP
        x, y = pair[0].u(t - np.pi / 3), pair[1].u(t)
        i = x + (y - x) * [0.5, 0.35, 0.65][j % 3]
        require(min(i) >= 0, "control")
        label = f"m{us}"
        q = {
            "label": label,
            "tick": float(tick),
            "theta": float(tick * STEP),
            "amps": i.tolist(),
        }
        p = {**q, **state(pair, t, i)}
        other = {**q, **inverse(pair, t, i)}
        states.append(
            {
                **q,
                "other": other,
                "other_hash": digest(other),
                "control": None,
                "grid": 1248,
                "prediction": p,
                "sha256": digest(p),
            }
        )
    return {
        **{
            k: OLD[k]
            for k in [
                "motor",
                "case",
                "limits",
                "solver",
                "units",
                "versions",
                "scale",
                "identity_j",
                "wheel_sha256",
                "cholesky",
            ]
        },
        "parent": PARENT,
        "revision": "M01-r43",
        "states": states,
        "attempts": len(states),
        "budget_s": 115,
        "model": sha(HERE / "surface.py"),
        "inputs": {
            **OLD["inputs"],
            **{
                f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
                for k in [35, 36, 37, 38, 39, 40, 41, 42]
            },
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
