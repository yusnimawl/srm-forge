"""Audit the stopped control, two flanking probes and six occupied extremes."""

from pathlib import Path

import numpy as np

from ..r32.plan import BASE, ROOT, STEP, digest, persist, read, require, sha
from ..r32.plan import PLAN as OLD
from ..r32.probes import chart

PARENT = "169d18dc188eb1c0e2f56d8e9946a9ec12cf5184"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r34"


TRACE = ROOT / "runs/m01-r33/trace-200.json"


def select(trace, stopped):
    require(
        len(trace) == 2750
        and all(r["ns"] == 275200 + 200 * j for j, r in enumerate(trace)),
        "trace",
    )
    yield "rejected", stopped
    for ns in [627000, 630600]:
        yield f"flank{ns}", next(r for r in trace if r["ns"] == ns)
    for j, p in enumerate("ABCD"):
        yield "peak" + p, max(trace, key=lambda r, j=j: r["amps"][j])
    yield "low", min(trace, key=lambda r: r["nm"])
    yield "high", max(trace, key=lambda r: r["nm"])


def generate():
    model = chart()
    require(min(model.bound()) > 1, "tangent")
    states = []
    stop = BASE / "m01-r33/rejected.json"
    require(
        sha(stop) == read(stop.parent / "manifest.json")["artifacts"][stop.name],
        "stopped",
    )
    for label, r in select(read(TRACE), read(stop)):
        tick = r["theta"] / STEP
        i = np.array(r["amps"])
        q = {
            "label": label,
            "tick": float(tick),
            "theta": float(tick * STEP),
            "amps": i.tolist(),
        }
        p = {**q, **model.state(tick, i)}
        states.append(
            {
                **q,
                "ns": r["ns"],
                "control": None,
                "grid": 1248,
                "prediction": p,
                "sha256": digest(p),
            }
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
        "revision": "M01-r34",
        "states": states,
        "attempts": len(states),
        "budget_s": 115,
        "model": OLD["model"],
        "trace_sha": sha(TRACE),
        "inputs": {
            "m01-r33/rejected.json": sha(stop),
            "m01-r33/manifest.json": sha(stop.parent / "manifest.json"),
            "m01-r32/manifest.json": sha(BASE / "m01-r32/manifest.json"),
            **OLD["inputs"],
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
