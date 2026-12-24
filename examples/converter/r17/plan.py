"""Current-space reach of the coupled Hermite model under equivalent flux changes."""

from pathlib import Path

import numpy as np

from ..r11.patch import STEP, interpolate
from ..r15.run import BASE, digest, persist, read, require, sha
from ..r15.run import PLAN as OLD

HERE = Path(__file__).parent
PARENT = "19cdb930cdcfd2d0f658b38cd55d6a905bb12027"


def probes():
    z = read(BASE / "m01-r11/jets.json")
    a, b = z["lower"], z["upper"]
    x = np.array(a["amps"])
    for j in (1, 0):
        for n, us in enumerate((-5, 5, -12.5, 12.5, -25, 25)):
            t = 35.11 + 0.07 * (n + 6 * j)
            mat = interpolate(a, b, t, x)["h"]
            i = x.copy()
            i[3] = 0
            # Solve on the conducting block. Removing D's 0.1 A changes the RHS.
            i[:3] += np.linalg.solve(
                mat[:3, :3], 0.000293 * us * np.eye(3)[j] + mat[:3, 3] * x[3]
            )
            require(i.min() >= 0, "negative probe")
            yield "AB"[j] + str(n), t, i, us
    for k, current in enumerate((58.99, 59.0, 59.01)):
        yield f"join{k}", 35.965, np.array([38.8, current, 67.2, 0]), 0


def generate():
    z = read(BASE / "m01-r11/jets.json")
    states = []
    for label, t, i, us in probes():
        q = {"label": label, "tick": t, "theta": t * STEP, "amps": i.tolist()}
        p = {**q, **interpolate(z["lower"], z["upper"], t, i)}
        states.append(
            {
                **q,
                "prediction": p,
                "sha256": digest(p),
                "control": None,
                "grid": 1248,
                "equivalent_us": us,
                "wide": interpolate(z["lower"], z["four"], t, i),
            }
        )
    return {
        **{
            k: OLD[k]
            for k in ("motor", "case", "limits", "solver", "units", "versions", "scale")
        },
        "revision": "M01-r17",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "model": sha(HERE.parent / "r11/patch.py"),
        "identity_j": 1e-6,
        "budget_s": 390,
        "inputs": {
            k: sha(BASE / k)
            for k in ("m01/manifest.json", "m01-r11/jets.json", "m01-r16/manifest.json")
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
