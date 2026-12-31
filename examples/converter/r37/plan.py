"""A second pitch of direct placement, including the original failure angle."""

from pathlib import Path

import numpy as np

from ..r31.plan import (
    BASE,
    CARRIER,
    CFG,
    DT,
    RATE,
    ROOT,
    STEP,
    command,
    digest,
    persist,
    read,
    require,
    sha,
)
from ..r31.plan import PLAN as OLD
from ..r31.plan import cut as segment
from ..r33.replay import initialize, step

PARENT = "743a5ed3f36d0a4edc52da115f9b8b2e6bcdec26"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r37"
PREVIOUS = BASE / "m01-r36/result-50.json"
START = 825000
STOP = 1375000
CRITICAL = 1144100


def generate():
    inputs = {**OLD["inputs"]}
    for p in [
        PREVIOUS,
        BASE / "m01-r36/manifest.json",
        BASE / "m01-r35/manifest.json",
        BASE / "m01/result.json",
    ]:
        inputs[str(p.relative_to(BASE))] = sha(p)
    require(
        inputs["m01-r36/result-50.json"]
        == read(PREVIOUS.parent / "manifest.json")["artifacts"][PREVIOUS.name],
        "prefix hash",
    )
    sources = {**OLD["sources"]}
    for f in (
        "r37/run.py",
        "r37/plan.py",
        "r33/replay.py",
        "r36/run.py",
        "r35/local.py",
        "r32/probes.py",
    ):
        p = HERE.parent / f
        sources[str(p.relative_to(ROOT))] = sha(p)
    require(all(sha(ROOT / f) == h for f, h in sources.items()), "source")
    return {
        **OLD,
        "parent": PARENT,
        "inputs": inputs,
        "sources": sources,
        "model": digest(sources),
        "revision": "M01-r37",
        "start_ns": START,
        "stop_ns": STOP,
        "critical": CRITICAL,
        "max_attempts": 110,
        "budget_s": 485,
    }


def prefix(lib):
    first, duty, z, prior = initialize(lib, DT)
    prior_run = read(PREVIOUS)
    events = []
    for start, s in zip(
        range(first["ns"], START, CARRIER), prior_run["samples"], strict=True
    ):
        require(s["ns"] == start and np.array_equal(s["duty"], duty), "prefix order")
        u, z, adc = command(start * 1e-9, np.array(s["amps"]), z, CFG)
        require(
            np.array_equal(u, s["request"])
            and np.array_equal(z, s["integrator"])
            and np.array_equal(adc, s["adc"]),
            "prefix ADC",
        )
        for t in range(start, start + CARRIER, DT):
            g, _ = step(lib, t * 1e-9, duty)
            for k in np.flatnonzero(g != prior):
                events.append([t, int(k), int(g[k])])
            prior = g
        duty = u
    last = prior_run["snapshots"][-1]
    require(
        last["ns"] == START
        and events == prior_run["effective"]
        and np.array_equal(last["gates"], prior),
        "prefix gates",
    )
    return {"end": START, "psi": last["flux"], "amps": last["amps"]}, duty, z


def cut(rows, start, maximum):
    for q in segment(rows, start, maximum):
        if q["start"] < CRITICAL < q["end"]:
            yield {**q, "end": CRITICAL, "theta": CRITICAL * 1e-9 * RATE * STEP}
            q = {**q, "start": CRITICAL}
        yield q


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
