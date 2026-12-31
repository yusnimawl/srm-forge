"""Freeze the r9 reduced predictions for fresh current and angle pairs."""

import os
import time
from pathlib import Path

import numpy as np

from ..r9.run import (
    BASE,
    digest,
    geometry,
    git,
    persist,
    read,
    require,
    resources,
    setup,
    sha,
)
from ..r9.run import OUT as SNAP
from ..r9.run import PLAN as OLD

HERE = Path(__file__).parent
PARENT = "cfcad54d0c296f4c455947b2a30534f049833c4c"


def requests():
    # Hold the same new current across increasing angular displacements.
    current = [34.2, 54.1, 66.0, 0.1]
    for name, t, i in [
        ("inside", 35.4, current),
        ("lower", 34.5, current),
        ("upper", 36.5, current),
        ("two", 37.5, current),
        ("four", 39.5, current),
        ("offset", 35.6, [27.0, 45.0, 73.0, 8.0]),
        ("high", 35.6, [14.0, 24.0, 134.0, 80.0]),
    ]:
        yield {"label": name, "tick": t, "amps": i, "theta": t * (np.pi / 624)}


def generate():
    plan = read(HERE / "plan.json")
    require(
        plan["model"] == sha(HERE.parent / "r9/reduced.py")
        and plan["parent"] == PARENT,
        "identity",
    )
    for f, k in plan["inputs"].items():
        require(sha(BASE / f) == k, "input")
    for q, state in zip(requests(), plan["states"], strict=True):
        require(
            all(state[k] == v == state["prediction"][k] for k, v in q.items())
            and digest(state["prediction"]) == state["sha256"],
            "request",
        )
    return plan


def main():
    from ..r9.reduced import Reduced

    start = time.monotonic()
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    require(
        h["published"] == git("rev-parse", "HEAD") == PARENT
        and h["scope"] == "M01 only"
        and not h["pending"]
        and not h.get("pause")
        and h["cost_s"] + 120 < 9000
        and h["model"] == OLD["model"]
        and sha(Path(h["brief"])) == h["mandate"]
        and not (HERE / "plan.json").exists(),
        "guard",
    )
    with resources(SNAP) as monitor:

        def check():
            monitor()
            require(
                read(hold) == h
                and time.monotonic() - start < 120
                and not any(
                    (SNAP.parent / f"m01-r{j}/pause").exists() for j in range(5, 11)
                ),
                "interrupted",
            )

        check()
        ctx = setup(OLD)
        labels = []
        for q in OLD["states"]:
            name = q["label"]
            r = read(BASE / "m01-r9" / (name + ".json"))
            require(
                sha(SNAP / (name + ".npz")) == r["basis_sha"]
                and geometry(ctx[0], q["theta"]) == r["mesh"],
                "snapshot",
            )
            labels.append(name)
        model = Reduced(ctx, SNAP, labels)
        states = []
        for q in requests():
            check()
            v, _ = model.state(q["tick"], np.array(q["amps"]))
            p = {**q, **v}
            states.append(
                {
                    **q,
                    "prediction": p,
                    "sha256": digest(p),
                    "grid": 1248,
                    "control": None,
                }
            )
        check()
        plan = {
            k: OLD[k]
            for k in (
                "case",
                "motor",
                "limits",
                "units",
                "identity_j",
                "control_abs",
                "solver",
                "scale",
                "versions",
                "model",
            )
        }
        plan.update(
            revision="M01-r10",
            parent=PARENT,
            inputs={"m01-r9/manifest.json": sha(BASE / "m01-r9/manifest.json")},
            states=states,
            attempts=len(states),
            budget_s=300,
            preparation_s=time.monotonic() - start,
        )
        persist(HERE / "plan.json", plan)
        generate()
        h.update(
            cost_s=h["cost_s"] + plan["preparation_s"],
            next="verify and commit r10 plan before any fields",
        )
        persist(hold, h)


if __name__ == "__main__":
    main()
