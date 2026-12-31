"""Calibrate at the two displaced late states. No extrapolation of r20."""

from pathlib import Path

import numpy as np

from ..r15.run import BASE, ROOT, digest, persist, read, require, sha
from ..r19.plan import PLAN as OLD
from ..r20.path import anchors, restore

PARENT = "81d4494a27f64607c099ee091a59702fa37519d4"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r21"


def generate():
    m = restore()
    states = []
    for a, old in zip(list(anchors())[-2:], OLD["states"][-2:], strict=True):
        target = np.array(old["prediction"]["psi"])[2:]
        shift = np.linalg.solve(
            np.array(a["h"])[2:, 2:], target - np.array(a["psi"])[2:]
        )
        i = np.array(a["amps"])
        i[2:] += shift
        t = old["tick"]
        require(
            2 < np.linalg.norm(shift) < 9 and i.min() >= 0 and i.max() < 60,
            "displacement",
        )
        q = {
            "label": old["label"].replace("future", "shift"),
            "amps": i.tolist(),
            "tick": t,
            "theta": old["theta"],
        }
        p = {**q, **m.state(t, i)}
        states.append(
            {
                **q,
                "grid": 1248,
                "control": None,
                "prediction": p,
                "sha256": digest(p),
                "target_cd": target,
            }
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
                "identity_j",
            )
        },
        "revision": "M01-r21",
        "parent": PARENT,
        "states": states,
        "attempts": 2,
        "budget_s": 90,
        "inputs": {
            k: sha(BASE / k)
            for k in (
                "m01/manifest.json",
                "m01-r19/manifest.json",
                "m01-r20/manifest.json",
            )
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())

PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
