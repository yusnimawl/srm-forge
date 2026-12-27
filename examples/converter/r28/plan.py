"""Place direct flux-driven fields during the first fractional command."""

from pathlib import Path

import numpy as np

from ..r23.run import CFG, RATE, STEP, R, command, step
from ..r27.plan import BASE, ROOT, digest, persist, read, require, sha
from ..r27.plan import PLAN as OLD

PARENT = "5e43ba4d2f1014acbe54a2d57475752a6b88ac34"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r28"
START = 225000
STOP = 275000
PREVIOUS = BASE / "m01-r23/result-50.json"
SEED = ROOT / "runs/m01-r24/end.npz"


def generate():
    inputs = {"m01/" + n: sha(BASE / "m01" / n) for n in ["manifest.json"]}
    for key in [
        "m01-r23/result-50.json",
        "m01-r24/end.json",
        "m01-r24/end-check.json",
        "m01-r27/manifest.json",
    ]:
        p = BASE / key
        inputs[key] = sha(p)
        if p.name != "manifest.json":
            require(
                inputs[key] == read(p.parent / "manifest.json")["artifacts"][p.name],
                "seed hash",
            )
    sources = {
        str(p.relative_to(ROOT)): sha(p)
        for p in [
            HERE / "field.py",
            HERE / "run.py",
            HERE / "plan.py",
            HERE.parent / "r27/flux.py",
            HERE.parent / "r14/bridge.py",
            HERE.parent / "r14/gates.c",
            ROOT / "src/srmsil/c/sim/srm_converter.c",
        ]
    }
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
            ]
        },
        "parent": PARENT,
        "inputs": inputs,
        "sources": sources,
        "model": digest(sources),
        "revision": "M01-r28",
        "budget_s": 125,
        "max_attempts": 12,
        "max_step_ns": 10000,
        "gates_ns": 50,
        "start_ns": START,
        "stop_ns": STOP,
        "resistance": R,
        "grid": 1248,
        "peak_guard_a": 170,
        "seed": read(BASE / "m01-r24/end.json")["basis_sha"],
    }


def gate_schedule(lib):
    """Reconstruct SIL state from startup. No later command takes effect before STOP."""
    lib.init(50e-9, 0)
    previous = read(PREVIOUS)
    i0 = previous["snapshots"][-1]
    require(i0["ns"] == START, "endpoint")
    duty = -np.ones(4)
    pending = {}
    integ = np.zeros(4)
    for sample in previous["samples"]:
        ns = sample["ns"]
        u, integ, adc = command(ns * 1e-9, np.array(sample["amps"]), integ, CFG)
        require(
            np.array_equal(u, sample["request"])
            and np.array_equal(adc, sample["adc"])
            and np.array_equal(integ, sample["integrator"]),
            "controller",
        )
        pending[ns + 50000] = u
    require(sorted(pending) == list(range(75000, START + 1, 50000)), "delay")
    rows = []
    for t in range(0, STOP, 50):
        duty = pending.pop(t, duty)
        g, v = step(lib, t * 1e-9, duty)
        if t < START:
            require(
                g.tolist()
                == ([0] * 4 if t < 75600 else [0, 3 if t < 125200 else 0, 3, 3]),
                "startup",
            )
            continue
        if not rows or rows[-1]["gates"] != g.tolist():
            rows.append(
                {
                    "start": t,
                    "gates": g.tolist(),
                    "v": v.tolist(),
                    "duty": duty.tolist(),
                }
            )
        require(rows[-1]["v"] == v.tolist(), "voltage")
        rows[-1]["end"] = t + 50
    return rows


def cut(schedule, max_step):
    start = START
    for row in schedule:
        require(row["start"] == start and row["end"] > start, "sequence")
        n = (row["end"] - start + max_step - 1) // max_step
        for end in np.rint(np.linspace(start, row["end"], n + 1)[1:]).astype(int):
            yield {
                **row,
                "start": start,
                "end": int(end),
                "theta": end * 1e-9 * RATE * STEP,
            }
            start = int(end)
    require(start == STOP, "stop")


def target(prev, q):
    dt = (q["end"] - q["start"]) * 1e-9
    extra = R * dt / 2
    return np.array(prev["psi"]) + dt * np.array(q["v"]) - extra * np.array(
        prev["amps"]
    ), extra


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already frozen")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
