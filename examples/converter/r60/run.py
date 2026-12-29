"""One-count advance from a settled physical history, with protected off and clamp timing."""

import os
from dataclasses import asdict, replace
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r48.plan import BASE, PLAN, digest, persist, read, require, sha
from ..r54 import replay as control
from ..r55.run import PITCH, START, old, pair
from ..r56.run import evaluate
from ..r57 import run as base
from ..r57.run import FOLDER, block, end_ns, guarded
from ..r59.refine import restore, verified

HERE = Path(__file__).parent
SWITCH = end_ns(147)
ORIGINAL = control.CASE
ADVANCE = replace(ORIGINAL, on=ORIGINAL.on - 360 / 4096)
DEST = FOLDER / "advance-one"


def registration():
    require(
        digest(base.registration()) == digest(read(base.HERE / "plan.json")), "parent"
    )
    return {
        "controller": "advance-one",
        "switch_ns": SWITCH,
        "before": asdict(ORIGINAL),
        "after": asdict(ADVANCE),
        "step": 3,
        "first": 150,
        "stop": 159,
        "budget_s": 6500,
        "gradient": sha(BASE / "m01-r59/gradient.csv"),
        "source": sha(Path(__file__)),
        "restore": sha(HERE.parent / "r59/refine.py"),
        "parent": sha(base.HERE / "plan.json"),
    }


def reference(lib, dt, i):
    """Restart the C comparator only at a steady, unclamped level."""
    k = SWITCH // dt
    require(k < len(i) and SWITCH % dt == 0, "clock")
    g = np.empty(i.shape, np.uint8)
    initial = np.zeros(12)
    for cfg, a, b in [(ORIGINAL, 0, k), (ADVANCE, k, len(i))]:
        if a:
            width = 2000 // dt
            require(
                np.isin(g[a - 1], [0, 3]).all()
                and (g[a - width : a] == g[a - 1]).all()
                and i[a - width : a].max() < ORIGINAL.limit - 1,
                "handover",
            )
            initial[8:] = g[a - 1]
        lib(
            b - a,
            dt,
            a * dt,
            np.ascontiguousarray(i[a:b]),
            cfg.vector(dt),
            initial,
            g[a:b],
            np.full((b - a, 4), np.nan),
        )
    return g


def run(session):
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    root_guide = old.recorded(ref, 50, np.zeros((SWITCH // 50, 4)))
    traces = {dt: verified(147, dt) for dt in (100, 50)}
    m = restore(root_guide, traces, 147)
    ctx = old.setup(PLAN)
    last = pair(traces, START + 144 * PITCH, START + 147 * PITCH)
    results = []
    DEST.mkdir(exist_ok=True)
    with (
        patch.object(old, "CASE", ADVANCE),
        patch.object(control, "CASE", ADVANCE),
        patch.object(control, "recorded", reference),
    ):
        guide = reference(ref, 50, np.zeros((end_ns(159) // 50, 4)))
        require(np.array_equal(guide[: SWITCH // 50], root_guide), "prefix")
        for j in range(150, 160, 3):
            stop = end_ns(j)
            folder = DEST / str(stop)
            m = block(
                session, folder, stop, m, traces, ctx, guide, lib, ref, kernel, native
            )
            w = pair(traces, START + (j - 3) * PITCH, START + j * PITCH)
            a = evaluate(last, w)
            results.append({"end": stop, "action": a, **w})
            persist(session / "windows.json", results)
            print(
                j,
                w["fine"]["powers_w"]["converted_torque"],
                max(w["fine"]["phase"]["peak_a"]),
                w["difference"],
                a,
                flush=True,
            )
            if a != "building":
                break
            last = w


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "advance-one"
        and d["through_pitch"] == 159
        and d["additional_s"] <= 6500
        and digest(registration()) == digest(read(HERE / "plan.json"))
        and version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(f"advance-{len(d['receipts']):02}", d["additional_s"], run)
