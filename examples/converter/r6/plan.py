"""Two untouched off-grid predictions and four spatial checks."""

from pathlib import Path

from ..r4.run import persist
from ..r5.plan import STEP, digest, read, require, sha
from ..r5.run import PLAN
from .model import DATA, Patch

HERE = Path(__file__).parent
PARENT = "276b86e29e17f2dd349724ef3584e2ceaeea9f2f"


def generate():
    for f, key in read(DATA / "manifest.json")["artifacts"].items():
        require(sha(DATA / f) == key, "r5 drift")
    model = Patch()
    plan = {
        k: PLAN[k]
        for k in (
            "case",
            "motor",
            "limits",
            "solver",
            "scale",
            "units",
            "versions",
            "identity_j",
            "control_abs",
        )
    }
    states = []
    for tick, f, grid in [
        (35.25, 0.25, 1248),
        (35.75, 0.75, 1248),
        (35, 0, 2496),
        (35.5, 0, 2496),
        (36, 0, 2496),
        (35.25, 0.25, 2496),
    ]:
        i = model.ends[0] + f * model.d
        w, p, h, t = model.state(tick, i)
        q = {
            "tick": tick,
            "label": f"g{grid}-{tick}",
            "theta": tick * STEP,
            "amps": i.tolist(),
        }
        pred = {**q, "psi": p, "h": h, "nm": t, "joule": w}
        states.append(
            {
                **q,
                "grid": grid,
                "fraction": f,
                "prediction": pred,
                "control": None,
                "sha256": digest(pred),
            }
        )
    return {
        **plan,
        "revision": "M01-r6",
        "parent": PARENT,
        "model": sha(HERE / "model.py"),
        "inputs": sha(DATA / "manifest.json"),
        "attempts": 6,
        "budget_s": 480,
        "states": states,
        "scale_mesh": {"1248": 1, "2496": 0.75},
        "stop": "Diagnostic only. Stop on invalid reference. Score every valid case with the r4 limits.",
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
