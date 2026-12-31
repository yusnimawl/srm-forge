"""Hold out a fresh angle and displaced current in each gate interval cell."""

from pathlib import Path

from ..r31.plan import BASE, ROOT, STEP, digest, persist, read, require, sha
from ..r31.plan import PLAN as OLD
from .probes import chart, vectors

PARENT = "f18f95bc1d1d07a7bc581952c4a45f539ca8eb67"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r32"


def generate():
    model = chart()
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
        states.append(
            {**q, "control": None, "grid": 1248, "prediction": p, "sha256": digest(p)}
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
        "revision": "M01-r32",
        "states": states,
        "attempts": len(states),
        "budget_s": 420,
        "model": sha(HERE / "probes.py"),
        "inputs": {
            **OLD["inputs"],
            "m01-r31/manifest.json": sha(BASE / "m01-r31/manifest.json"),
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
