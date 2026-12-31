from pathlib import Path

from ..r4.run import persist
from ..r5.plan import BASE, STEP, require, sha
from ..r10.run import PLAN as PRIOR

PARENT = "b633c2d287e684c6af1cd6535dd09173462cfed8"
HERE = Path(__file__).parent


def generate():
    ticks = [20, 23, 26, 29, 32, 35, 38, 42, 46, 50, 54]
    return {
        **{
            k: PRIOR[k]
            for k in ("case", "motor", "limits", "units", "solver", "scale", "versions")
        },
        "states": [
            {"label": f"zero-{t}", "tick": t, "theta": t * STEP, "amps": [0.0] * 4}
            for t in ticks
        ],
        "parent": PARENT,
        "inputs": {
            k: sha(BASE / k)
            for k in (
                "m01/manifest.json",
                "m01-r2/registration.json",
                "m01-r4/turn_on.json",
            )
        },
        "revision": "M01-r12",
        "model": sha(HERE / "patch.py"),
        "attempts": len(ticks),
        "budget_s": 240,
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "prior registration")
    persist(HERE / "plan.json", generate())
