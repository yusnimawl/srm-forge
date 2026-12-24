"""Independently test actual peak, closest approach to the guard and extinction."""

from pathlib import Path

import numpy as np

from ..r22.plan import BASE, ROOT, Startup, digest, persist, read, require, sha
from ..r22.plan import PLAN as OLD

PARENT = "0ef9c3272057b9db8d902b1fac33f1c473953e72"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r24"


def select(trace, summary):
    time = summary["extinction_ns"]
    require(
        len(trace) == 2988
        and all(r["ns"] == 75650 + j * 50 for j, r in enumerate(trace)),
        "time",
    )
    peak = max(trace, key=lambda r: r["amps"][3])
    require(peak["amps"][3] == summary["peak_a"][3], "peak")
    edge = next(j for j, r in enumerate(trace) if r["ns"] >= time)
    require(trace[edge - 1]["amps"][1] > 0 == trace[edge]["amps"][1], "extinction")
    far = max(trace, key=lambda r: r["distance_a"])
    require(far["distance_a"] == summary["max_distance_a"], "distance")
    yield "b-peak", max(trace, key=lambda r: r["amps"][1])
    yield "return", trace[edge - 1]
    yield "blocked", trace[edge]
    yield "d-peak", peak
    yield "furthest", far
    yield "end", trace[-1]


def generate():
    path = ROOT / "runs/m01-r23/trace-50.json"
    f = BASE / "m01-r23/result-50.json"
    require(sha(f) == read(f.parent / "manifest.json")["artifacts"][f.name], "summary")
    m = Startup()
    states = []
    for label, r in select(read(path), read(f)):
        i = np.array(r["amps"])
        t = r["tick"]
        q = {"label": label, "tick": t, "theta": t * (np.pi / 624), "amps": r["amps"]}
        p = {**q, **m.state(t, i)}
        np.testing.assert_allclose(p["psi"], r["flux"], atol=1e-13)
        np.testing.assert_allclose(p["nm"], r["nm"], atol=1e-10)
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
            for k in (
                "motor",
                "case",
                "limits",
                "solver",
                "units",
                "versions",
                "scale",
                "model",
                "identity_j",
            )
        },
        "revision": "M01-r24",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "budget_s": 165,
        "trace_hash": sha(path),
        "inputs": {
            f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
            for k in (17, 19, 20, 21, 22, 23)
        },
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
