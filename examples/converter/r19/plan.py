"""Validate the interrupted trajectory and survey the next command interval."""

import hashlib
from pathlib import Path

import numpy as np

from ..r15.patch import STEP, restore
from ..r15.run import BASE, ROOT, digest, persist, read, require, sha
from ..r15.run import PLAN as OLD
from ..r16.model import Table, state
from ..r18.run import RATE, R

PARENT = "52f956d399197dec0a777b6b62e345d202fad9bd"
HERE = Path(__file__).parent


def static_cases(m):
    saved = read(BASE / "m01-r18/result-50.json")
    for a in saved["states"]:
        if a["ns"] in (125200, 170400, 170450, 180600):
            yield "pilot-" + str(a["ns"]), a["tick"], np.array(a["amps"])
    for us in (189, 198, 207, 216, 225):
        # Static estimates from the final endpoint, extrapolating copper
        # drop at its initial value. No commanded current or gate update.
        s = saved["states"][-1]
        tick = us * 1e-6 * RATE
        psi = np.array(s["flux"])[2:] + (us - 180.6) * 1e-6 * (
            293 - R * np.array(s["amps"])[2:]
        )
        amps = np.zeros(4)
        amps[2:] = np.linalg.solve(m.curve(tick * STEP)[2:, 2:], psi)
        require(amps.min() >= 0, "range")
        yield "future-" + str(us), tick, amps


def generate():
    table = np.load(ROOT / "runs/m01-r1/table.npy")
    cfg = read(BASE / "m01/manifest.json")["map"]
    require(
        hashlib.sha256(table.tobytes()).hexdigest() == cfg["table_sha256"], "archive"
    )
    tab = Table(table[:, :121], cfg["current_step_a"])
    m = restore()
    states = []
    for label, t, i in static_cases(m):
        q = {"label": label, "tick": t, "theta": t * STEP, "amps": i.tolist()}
        p = {**q, **m.state(t, i)}
        z = tab.coefficients(t, i)
        states.append(
            {
                **q,
                "control": None,
                "grid": 1248,
                "prediction": p,
                "sha256": digest(p),
                "values": z,
                "alternative": state(m, t, i, z, "current"),
            }
        )
    return {
        **{
            k: OLD[k]
            for k in ("motor", "case", "limits", "solver", "units", "versions", "scale")
        },
        "revision": "M01-r19",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "model": sha(HERE.parent / "r15/patch.py"),
        "identity_j": 1e-6,
        "budget_s": 240,
        "inputs": {
            k: sha(BASE / k)
            for k in (
                "m01/manifest.json",
                "m01-r15/manifest.json",
                "m01-r16/manifest.json",
                "m01-r18/manifest.json",
            )
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())

OUT = ROOT / "runs/m01-r19"
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
