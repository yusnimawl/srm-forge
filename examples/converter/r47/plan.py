"""A half-carrier cold start, one independent field per nonzero cell and three time grids."""

from pathlib import Path

import numpy as np

from ..r14.bridge import step
from ..r31.plan import BASE, CFG, ROOT, command, digest, persist, read, require, sha
from ..r44.plan import PLAN as OLD

HERE = Path(__file__).parent
PARENT = "06121aa0459ab2d51b1cf4d63fe26af5cdb120d9"
OUT = ROOT / "runs/m01-r47"
START = 50000
STOP = 600000
ON = 50600
CEILING = 180000
PRIOR = 3718.702673436098
EXTENSION = {
    "prior": PARENT,
    "case": OLD["case"],
    "charged_s": PRIOR,
    "ceiling_s": CEILING,
    "mode": "offset pilot only",
}


class Shifted:
    """The carrier shifts by 25 us. Mechanical angle and ADC use physical time."""

    def __init__(self, lib):
        self.lib = lib

    def __getattr__(self, name):
        return getattr(self.lib, name)

    def advance(self, phase, direct, duty, t):
        return self.lib.advance(phase, direct, duty, t + 0.5 / 20000)


def prefix(lib, ns):
    lib.init(ns * 1e-9, 0)
    i = np.zeros(4)
    duty, z, adc = command(0.0, i, i.copy(), CFG)
    require(
        np.array_equal(duty, [-1, 1, 1, -1]) and not adc.any() and not z.any(),
        "initial command",
    )
    for t in range(0, START, ns):
        g, v = step(lib, t * 1e-9, -np.ones(4))
        require(not g.any() and np.all(v == -297), "zero history")
    return {"end": START, "amps": i, "psi": i}, duty, z


def generate():
    sources = {**OLD["sources"]}
    for p in [
        *sorted(HERE.glob("*.py")),
        *(
            HERE.parent / n
            for n in (
                "r5/field.py",
                "r5/run.py",
                "r4/checks.py",
                "r15/patch.py",
                "r20/path.py",
                "r39/model.py",
                "r40/replay.py",
                "worker.cpp",
            )
        ),
    ]:
        sources[str(p.relative_to(ROOT))] = sha(p)
    require(all(sha(ROOT / f) == h for f, h in sources.items()), "sources")
    inputs = {
        **OLD["inputs"],
        **{
            f"m01-r{j}/manifest.json": sha(BASE / f"m01-r{j}/manifest.json")
            for j in (12, 15, 44, 45, 46)
        },
    }
    require(all(sha(BASE / f) == h for f, h in inputs.items()), "inputs")
    return {
        **OLD,
        "revision": "M01-r47",
        "parent": PARENT,
        "extension": EXTENSION,
        "radius_a": 1.27,
        "guard_a": 170,
        "offset": 0.5,
        "start_ns": START,
        "stop_ns": STOP,
        "grids": [200, 100, 50],
        "max_attempts": 190,
        "budget_s": 890,
        "inputs": inputs,
        "sources": sources,
        "model": digest(sources),
        "validation": "freeze all displaced cell midpoints before independent zero-start solves; replay only after every comparison passes",
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
