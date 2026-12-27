"""Hold out a fresh angle and displaced current in each gate interval cell."""

from pathlib import Path

from ..r37.plan import BASE, ROOT, STEP, digest, persist, read, require, sha
from ..r37.plan import PLAN as OLD
from .model import chart, vectors

PARENT = "5a72ce8fcbd8047d3f00717634b738dd434e65f8"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r39"


def generate():
    model = chart()
    old = chart(False)
    require(min(model.bound()) > 1, "tangent")
    states = []
    for label, tick, i in vectors(model):
        q = {
            "label": label,
            "tick": float(tick),
            "theta": float(tick * STEP),
            "amps": i.tolist(),
        }
        p = {**q, **model.state(tick, i)}
        other = {**q, **old.state(tick, i)}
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
        "revision": "M01-r39",
        "states": states,
        "attempts": len(states),
        "budget_s": 420,
        "model": sha(HERE / "model.py"),
        "inputs": {
            **OLD["inputs"],
            **{
                f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
                for k in [35, 36, 37, 38]
            },
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
