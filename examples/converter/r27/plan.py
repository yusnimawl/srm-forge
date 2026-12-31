"""Recover five saved states from prescribed linkage including blocked phases."""

from pathlib import Path

import numpy as np

from ..r23.run import R
from ..r26.plan import BASE, ROOT, digest, persist, read, require, sha
from ..r26.plan import PLAN as OLD

HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r27"
PARENT = "3b9dcc36420abfc0b53e5f6e9eb40ff1c5d073d2"
CONTROLS = ((24, "d-peak"), (24, "return"), (24, "blocked"), (17, "A4"), (10, "high"))


def generate():
    inputs = {"m01/manifest.json": sha(BASE / "m01/manifest.json")}
    states = []
    for n, (k, label) in enumerate(CONTROLS):
        root = BASE / f"m01-r{k}"
        f = root / (label + ".json")
        c = root / (label + "-check.json")
        for path in (f, c):
            inputs[str(path.relative_to(BASE))] = sha(path)
        a = read(f)
        ctl = read(c)["physical"]
        q = {
            "label": label,
            "tick": a["tick"],
            "theta": a["theta"],
            "amps": a["requested"],
        }
        p = {
            **q,
            **{key: ctl[key] for key in ("nm", "psi", "h")},
            "joule": ctl["coenergy"],
        }
        i = np.array(q["amps"])
        extra = R * [0.0, 50e-9, 50e-9, 5e-6, 10e-6][n] / 2
        target = np.array(ctl["psi"]) + extra * i - (i == 0) * 297 * 50e-9
        states.append(
            {
                **q,
                "grid": 1248,
                "control": ctl,
                "prediction": p,
                "sha256": digest(p),
                "target": target,
                "extra_h": extra,
            }
        )
    return {
        **OLD,
        "revision": "M01-r27",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "model": sha(HERE / "flux.py"),
        "budget_s": 165,
        "inputs": inputs,
        "inverse_control": {"a": 1e-5, "wb": 1e-8},
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
