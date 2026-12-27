"""Displace C and D linkage by the first-on timing differences, for static tests only."""

import hashlib
from pathlib import Path

import numpy as np

from ..r16.model import Table
from ..r23.run import RATE
from ..r24.plan import BASE, ROOT, Startup, digest, persist, read, require, sha
from ..r24.plan import PLAN as OLD
from .extension import STEP, coefficients, predict

PARENT = "f37b0b9302c6cb75b0af5f2e10a1c69ceccef730"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r25"


def probes(m):
    for us in (182.5, 197.5, 211.5, 222.5):
        t = us * 1e-6 * RATE
        theta = t * STEP
        origin = m.u(theta)
        H = m.H(theta)
        for k, delays in enumerate(((-12.5, 37.5), (-25.0, 25.0), (12.5, 12.5)), 1):
            # The quarter-offset request changes to A before the final angle.
            if us > 212.5 and k == 1:
                continue
            change = -293e-6 * np.array(delays)
            i = np.zeros(4)
            i[2:] = origin[2:] + np.linalg.solve(
                H[2:, 2:], change + H[2:, :2] @ origin[:2]
            )
            yield f"t{int(us)}-q{k}", t, i, change


def generate():
    m = Startup()
    table = np.load(ROOT / "runs/m01-r1/table.npy")
    cfg = read(BASE / "m01/manifest.json")["map"]
    require(hashlib.sha256(table.tobytes()).hexdigest() == cfg["table_sha256"], "table")
    tab = Table(table[:, :121], cfg["current_step_a"])
    states = []
    for label, t, i, change in probes(m):
        q = {"label": label, "tick": t, "theta": t * STEP, "amps": i.tolist()}
        v = coefficients(tab, m, t, i)
        p = {**q, **predict(m, t, i, v)}
        states.append(
            {
                **q,
                "prediction": p,
                "sha256": digest(p),
                "control": None,
                "grid": 1248,
                "quadratic": predict(m, t, i),
                "values": v,
                "change_cd": change,
            }
        )
    return {
        **{
            k: OLD[k]
            for k in (
                "motor",
                "case",
                "limits",
                "solver",
                "units",
                "versions",
                "scale",
                "identity_j",
            )
        },
        "revision": "M01-r25",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "model": sha(HERE / "extension.py"),
        "budget_s": 245,
        "inputs": {
            k: sha(BASE / k)
            for k in (
                "m01/manifest.json",
                "m01-r22/manifest.json",
                "m01-r24/manifest.json",
            )
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
