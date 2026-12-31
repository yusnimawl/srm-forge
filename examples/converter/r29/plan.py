"""Hold out a fresh angle and displaced current in each gate interval cell."""

from pathlib import Path

from ..r28.plan import BASE, ROOT, STEP, digest, persist, read, require, sha
from ..r28.plan import PLAN as OLD
from .model import build

PARENT = "6dead37c5b4cb47b9807c13d42146d331d312bce"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r29"


def generate():
    model = build()
    require(min(model.bound()) > 1, "tangent")
    states = []
    for j, (a, b) in enumerate(zip(model.x[:-1], model.x[1:], strict=True)):
        t = (a + b) / 2
        tick = t / STEP
        i = model.u(t)
        i[1] = 0
        if j < 2:
            i[0] = 0
            i[2] += 0.02
            i[3] += 0.025 * (-1) ** j
        else:
            i[0] += 0.35 * (-1) ** j
            i[2] -= 0.25
            i[3] += 0.65 * (-1) ** (j + 1)
        require(min(i) >= 0, "current")
        q = {
            "label": f"c{j}",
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
        "revision": "M01-r29",
        "states": states,
        "attempts": len(states),
        "budget_s": 125,
        "model": sha(HERE / "model.py"),
        "inputs": {
            **OLD["inputs"],
            "m01-r28/manifest.json": sha(BASE / "m01-r28/manifest.json"),
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
