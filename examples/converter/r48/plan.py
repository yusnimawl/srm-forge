"""Zero offset only, from verified startup to two consecutive 32-pitch windows."""

import math
from pathlib import Path

from ..r31.plan import BASE, ROOT, digest, persist, read, require, sha
from ..r47.plan import PLAN as OLD

PARENT = "c95e72b1d169a99ab06af8f5907aece13f90ce3f"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r48"
PRIOR = 4176.862673436098
MANDATE = {
    "base": PARENT,
    "case": OLD["case"],
    "prior_s": PRIOR,
    "additional_s": 45000,
    "ceiling_s": 180000,
    "offset": 0,
    "windows": [32, 32],
    "start_pitch": 4,
}
START = 1375000
PITCH = 1e10 / 18961.8
STOP = 25000 + 50000 * math.ceil((68 * PITCH - 25000) / 50000)
ENDS = [*range(2425000, STOP, 1050000), STOP]


def generate():
    paths = [
        *sorted(HERE.glob("*.py")),
        ROOT / "examples/drive_lab/run_block_a.py",
        HERE.parent / "r47_retry.py",
        HERE.parent / "r29/model.py",
        ROOT / "src/srmsil/c/plant/srm_plant.c",
    ]
    sources = {**OLD["sources"], **{str(f.relative_to(ROOT)): sha(f) for f in paths}}
    inputs = {
        **OLD["inputs"],
        **{
            f"m01-r{n}/manifest.json": sha(BASE / f"m01-r{n}/manifest.json")
            for n in (37, 39, 40, 44, 47)
        },
    }
    for ns in OLD["grids"]:
        name = f"result-{ns}.json"
        p = BASE / "m01-r40" / name
        require(sha(p) == read(p.parent / "manifest.json")["artifacts"][name], "prefix")
        inputs["m01-r40/" + name] = sha(p)
    require(
        all(sha(ROOT / p) == h for p, h in sources.items())
        and all(sha(BASE / p) == h for p, h in inputs.items()),
        "source or data drift",
    )
    return {
        **OLD,
        "revision": "M01-r48",
        "eligible_grids": [100, 50],
        "parent": PARENT,
        "extension": MANDATE,
        "offset": 0,
        "start_ns": START,
        "stop_ns": STOP,
        "block_ends_ns": ENDS,
        "max_attempts": 460,
        "budget_s": 45000,
        "inputs": inputs,
        "sources": sources,
        "model": digest(sources),
        "validation": "One independently solved displaced midpoint per interval before replay. No extrapolation. Stop for repair at a failed cell or unsupported trajectory.",
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
