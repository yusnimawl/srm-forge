"""Hold out a fresh angle and displaced current in each gate interval cell."""

from pathlib import Path

from ..r34.plan import BASE, ROOT, STEP, digest, persist, read, require, sha
from ..r34.plan import PLAN as OLD
from .local import build

PARENT = "775d9c55723826701bf305e1d9f62b166761d3fa"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r35"


def vectors(m, j):
    for k in range(4):
        a, b = m.x[j + k : j + k + 2]
        for n, alpha in enumerate((0.35, 0.68)):
            t = a + (b - a) * alpha
            i = m.u(t)
            i[3] += (1 if n else -1) * 0.46
            i[2] += (-1) ** k * 0.26
            require(min(i) > 0, "probe")
            yield f"c{k}-{n}", t / STEP, i


def generate():
    model, j = build()
    require(min(model.bound()) > 1, "tangent")
    states = []
    for label, tick, i in vectors(model, j):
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
        "revision": "M01-r35",
        "states": states,
        "attempts": len(states),
        "budget_s": 105,
        "model": sha(HERE / "local.py"),
        "inputs": {
            **OLD["inputs"],
            "m01-r34/manifest.json": sha(BASE / "m01-r34/manifest.json"),
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
