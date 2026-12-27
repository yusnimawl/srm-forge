"""Place two further carrier histories for testing transverse transfer."""

from pathlib import Path

import numpy as np

from ..r31.plan import (
    BASE,
    CARRIER,
    CFG,
    DT,
    ROOT,
    command,
    cut,
    digest,
    persist,
    read,
    require,
    sha,
)
from ..r33.replay import step
from ..r37.plan import PLAN as OLD
from ..r40.replay import prefix as seed

PARENT = "23056672c825e30069a3dfb3dbf377ed5e52a85d"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r44"
PREVIOUS = BASE / "m01-r40/result-50.json"
START = 1375000
STOP = 2425000


def generate():
    inputs = {**OLD["inputs"]}
    for p in [
        PREVIOUS,
        BASE / "m01-r40/manifest.json",
        BASE / "m01-r43/manifest.json",
        BASE / "m01-r39/manifest.json",
        BASE / "m01-r35/manifest.json",
        BASE / "m01/result.json",
    ]:
        inputs[str(p.relative_to(BASE))] = sha(p)
    require(
        inputs["m01-r40/result-50.json"]
        == read(PREVIOUS.parent / "manifest.json")["artifacts"][PREVIOUS.name],
        "prefix hash",
    )
    sources = {**OLD["sources"]}
    for f in (
        "r44/run.py",
        "r44/rebuild.py",
        "r43/surface.py",
        "r39/model.py",
        "r44/plan.py",
        "r40/run.py",
        "r40/replay.py",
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
        "revision": "M01-r44",
        "start_ns": START,
        "stop_ns": STOP,
        "critical": None,
        "cut": cut.__name__,
        "max_attempts": 190,
        "budget_s": 850,
    }


def prefix(lib):
    first, duty, z, prior = seed(DT, lib)
    prior_run = read(PREVIOUS)
    snapshots = {s["ns"]: s for s in prior_run["snapshots"]}
    require(
        len(snapshots) == len(prior_run["snapshots"]) and max(snapshots) == START,
        "history",
    )
    events = []
    for start, s in zip(
        range(first["ns"], START, CARRIER), prior_run["samples"], strict=True
    ):
        require(
            s["ns"] == start
            and (first if start == first["ns"] else snapshots[start])["amps"]
            == s["amps"]
            and np.array_equal(s["duty"], duty),
            "prefix order",
        )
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
            if t + DT in snapshots:
                require(
                    np.array_equal(snapshots[t + DT]["gates"], g), "effective snapshot"
                )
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


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
