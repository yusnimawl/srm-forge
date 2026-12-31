"""One displaced interpolation test in each of ten cells, plus two near extinction."""

from pathlib import Path

import numpy as np

from ..r15.run import BASE, ROOT, digest, persist, read, require, sha
from ..r19.plan import PLAN as OLD
from .path import STEP, Chart, anchors

PARENT = "3e77a2b017400eef381dd36f068232052939ee83"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r20"


def probes(m):
    for n, (a, b) in enumerate(zip(m.x[:-1], m.x[1:], strict=True)):
        t = (a + b) / 2
        i = m.u(t)
        # C1 centers are mathematical interpolation coordinates, potentially
        # signed near extinction. Use a physical B current at each test.
        i[1] = i[1] if n < 4 else 0.0
        i[2] += 0.22 * (-1) ** n
        i[3] -= 0.45 + 0.1 * n
        require(i.min() >= 0, "probe current")
        yield f"cell-{n}", t / STEP, i
    for j, time in enumerate((170.92, 171.85)):
        tick = time * 1e-6 * 208 * 1896.18
        yield (
            f"edge-{j}",
            tick,
            np.array([0.0, 0.04 if not j else 0.0, 8.8, 47.5 + j * 0.35]),
        )


def generate():
    m = Chart(list(anchors()))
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
        "revision": "M01-r20",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "model": sha(HERE / "path.py"),
        "identity_j": 1e-6,
        "budget_s": 270,
        "inputs": {
            k: sha(BASE / k)
            for k in (
                "m01/manifest.json",
                "m01-r15/manifest.json",
                "m01-r19/manifest.json",
            )
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())

PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
