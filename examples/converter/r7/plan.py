"""Measure spatial error and cost at four archived, non-blind states."""

from pathlib import Path

import numpy as np

from ..r5.plan import BASE, STEP
from ..r6.run import PLAN as PRIOR
from ..r6.run import digest, persist, read, require, sha

PARENT = "d82be6fa69f0af76feb1ff063646195c017f2ae4"
HERE = Path(__file__).parent


def generate():
    reg = BASE / "m01-r2/registration.json"
    turn = BASE / "m01-r4/turn_on.json"
    extinction = BASE / "m01-r4/extinction.json"
    r = read(reg)["loaded"]
    inputs = [
        read(turn),
        read(extinction),
        max(r, key=lambda x: x["nm"]),
        min(r, key=lambda x: np.linalg.eigvalsh(x["h"])[0]),
    ]
    states = []
    for grid in (888, 2496):
        for v in inputs:
            q = {
                "tick": v["tick"],
                "theta": v["tick"] * STEP,
                "label": f"g{grid}-{v['tick']}",
                "amps": v["amps"],
            }
            # The earlier collector dropped coenergy. Half the linkage product is a
            # linear diagnostic only. It is excluded from all accuracy decisions.
            p = {
                **q,
                "psi": v["psi"],
                "nm": v["nm"],
                "h": v["h"],
                "joule": 0.5 * np.dot(v["amps"], v["psi"]),
            }
            states.append(
                {
                    **q,
                    "grid": grid,
                    "prediction": p,
                    "control": None,
                    "sha256": digest(p),
                }
            )
    d = {
        k: PRIOR[k]
        for k in (
            "motor",
            "case",
            "scale",
            "limits",
            "identity_j",
            "units",
            "versions",
            "solver",
            "control_abs",
        )
    }
    sources = {str(f.relative_to(BASE)): sha(f) for f in (reg, turn, extinction)}
    return {
        **d,
        "states": states,
        "inputs": sources,
        "model": digest(sources),
        "revision": "M01-r7",
        "parent": PARENT,
        "attempts": 8,
        "budget_s": 480,
        "scale_mesh": {"888": 1.0, "2496": 0.75},
        "preset": {"888": "screening", "2496": "full"},
        "stop": "Stop on invalid reference or guard. Retain mesh discrepancies. No retry.",
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "prior plan")
    persist(HERE / "plan.json", generate())
