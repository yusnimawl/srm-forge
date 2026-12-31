"""First traverse beyond a rotor pitch with sampled feedback and direct fields."""

from pathlib import Path

import numpy as np

from ..r28.plan import (
    BASE,
    RATE,
    ROOT,
    STEP,
    digest,
    persist,
    read,
    require,
    sha,
    target,
)
from ..r28.plan import PLAN as OLD
from ..r30.run import CFG, command, seed, step

PARENT = "ba0175c8996ef5ed5c9dc490c6996cabe12770f9"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r31"
START = 275000
STOP = 825000
CARRIER = 50000
DT = 50
PREVIOUS = BASE / "m01-r30/result-50.json"


def generate():
    files = [
        PREVIOUS,
        BASE / "m01-r23/result-50.json",
        BASE / "m01-r30/manifest.json",
        BASE / "m01/manifest.json",
    ]
    inputs = {str(p.relative_to(BASE)): sha(p) for p in files}
    for p in files[:2]:
        require(
            sha(p) == read(p.parent / "manifest.json")["artifacts"][p.name], "prefix"
        )
    paths = [
        HERE / "plan.py",
        HERE / "run.py",
        HERE.parent / "r30/run.py",
        HERE.parent / "r28/run.py",
    ]
    sources = {**OLD["sources"], **{str(p.relative_to(ROOT)): sha(p) for p in paths}}
    require(all(sha(ROOT / f) == h for f, h in sources.items()), "sources")
    return {
        **{
            k: OLD[k]
            for k in [
                "motor",
                "case",
                "cholesky",
                "wheel_sha256",
                "limits",
                "solver",
                "units",
                "versions",
                "scale",
                "identity_j",
                "max_step_ns",
                "grid",
                "peak_guard_a",
                "resistance",
            ]
        },
        "revision": "M01-r31",
        "inputs": inputs,
        "parent": PARENT,
        "sources": sources,
        "model": digest(sources),
        "start_ns": START,
        "stop_ns": STOP,
        "gates_ns": DT,
        "max_attempts": 105,
        "budget_s": 465,
        "warm_ns": 1500,
    }


def prefix(lib):
    first, duty, z = seed(DT, lib)
    before = read(PREVIOUS)
    adc = before["samples"][0]
    u, z, samples = command(first["ns"] * 1e-9, np.array(first["amps"]), z, CFG)
    require(
        np.array_equal(adc["request"], u)
        and np.array_equal(adc["adc"], samples)
        and np.array_equal(adc["integrator"], z),
        "duty",
    )
    edges = []
    for t in range(first["ns"], START, DT):
        gates, v = step(lib, t * 1e-9, duty)
        if not edges or gates.tolist() != edges[-1]["gates"]:
            edges.append({"ns": t, "gates": gates.tolist(), "v": v.tolist()})
    last = before["snapshots"][-1]
    require(edges == before["edges"] and last["ns"] == adc["due"] == START, "startup")
    return {"amps": last["amps"], "psi": last["flux"], "end": START}, u, z


def schedule(lib, duty, start):
    rows = []
    for t in range(start, start + CARRIER, DT):
        g, v = step(lib, t * 1e-9, duty)
        if not rows or g.tolist() != rows[-1]["gates"]:
            rows.append(
                {
                    "start": t,
                    "gates": g.tolist(),
                    "v": v.tolist(),
                    "duty": duty.tolist(),
                }
            )
        require(
            np.array_equal(v, np.where(g == 3, 293, np.where(g == 0, -297, -2)))
            and v.tolist() == rows[-1]["v"],
            "voltage",
        )
        rows[-1]["end"] = t + DT
    return rows


def cut(rows, start, maximum):
    left = start
    for row in rows:
        right = row["end"]
        require(
            row["start"] == left and right > left and right <= start + CARRIER, "edge"
        )
        n = (right - left + maximum - 1) // maximum
        for j in np.rint(np.linspace(left, right, n + 1)[1:]).astype(int):
            end = int(j)
            yield {**row, "start": left, "end": end, "theta": end * 1e-9 * RATE * STEP}
            left = end
    require(left == start + CARRIER, "window")


def request(prev, q):
    require(prev["end"] == q["start"], "initial state")
    t, extra = target(prev, q)
    return {**q, "target": t, "extra": extra}


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
