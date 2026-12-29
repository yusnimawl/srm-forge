"""Resolve the near-coincident comparator and phase turn-off with denser placements."""

import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r49.report import save
from ..r57.offset import compile_offsets
from ..r60 import screen
from .run import (
    CASE,
    DEST,
    HERE,
    PITCH,
    PLAN,
    START,
    block,
    checked,
    control,
    digest,
    end_ns,
    evaluate,
    guarded,
    old,
    pair,
    parent,
    persist,
    read,
    refine,
    registration,
    require,
    resume,
)

TARGET = DEST / "grazing"
EDGE = 91263850
PLACE = old.place


def dense(ctx, folder, guide, prefix, stop, check):
    # Reapply the original placement rule. Only shorten the step cap in the
    # approach to the predicted trip and on either side of phase B turn-off.
    require(PLAN["max_step_ns"] == 10000, "base placement")
    time = int(prefix["ns"][-1])

    def adapt():
        check()
        PLAN["max_step_ns"] = 500 if EDGE - 22000 <= time < EDGE + 8000 else 10000

    def direct(*args):
        nonlocal time
        row = old_direct(*args)
        time = row["end"]
        return row

    old_direct = old.direct
    with patch.dict(PLAN), patch.object(old, "direct", direct):
        rows = PLACE(ctx, folder, guide, prefix, stop, adapt)
    require(
        all(
            r["end"] - r["start"] <= 500
            for r in rows
            if EDGE - 12000 <= r["start"] < EDGE + 8000
        ),
        "placement",
    )
    return rows


def run(session):
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ctx = old.setup(PLAN)
    TARGET.mkdir(exist_ok=True)
    with patch.object(refine, "FOLDER", parent.DEST):
        traces = {dt: refine.verified(156, dt) for dt in (100, 50)}
    with (
        checked(),
        patch.object(parent, "ADVANCE", CASE),
        patch.object(control, "CASE", CASE),
        patch.object(old, "CASE", CASE),
        patch.object(control, "recorded", parent.reference),
    ):
        guides = {
            dt: parent.reference(ref, dt, np.zeros((end_ns(171) // dt, 4)))
            for dt in (100, 50)
        }
        m = resume(guides, traces)
        for j in [159, 162, 165, 168, 169, 170, 171]:
            stop = end_ns(j)
            folder = (DEST if j <= 168 else TARGET) / str(stop)
            require(j > 168 or (folder / "completed.json").exists(), "previous block")
            with patch.object(old, "place", dense if j == 169 else PLACE):
                try:
                    m = block(
                        session,
                        folder,
                        stop,
                        m,
                        traces,
                        ctx,
                        guides[50],
                        lib,
                        ref,
                        kernel,
                        native,
                    )
                except ValueError as e:
                    tb = e.__traceback__
                    while tb and tb.tb_frame.f_code != old.replay.__code__:
                        tb = tb.tb_next
                    if tb and tb.tb_frame.f_locals.get("rows"):
                        rows = tb.tb_frame.f_locals["rows"]
                        persist(
                            session / "approach.json",
                            [
                                {
                                    k: r[k]
                                    for k in [
                                        "ns",
                                        "amps",
                                        "duty",
                                        "gates",
                                        "distance_a",
                                    ]
                                }
                                for r in rows[-120:]
                            ],
                        )
                    raise
            if j > 168:
                print(j, [t["amps"].max() for t in traces.values()], flush=True)
        last = pair(traces, START + 165 * PITCH, START + 168 * PITCH)
        w = pair(traces, START + 168 * PITCH, START + 171 * PITCH)
        action = evaluate(last, w)
        persist(session / "windows.json", [{"end": end_ns(171), "action": action, **w}])
        print(
            w["fine"]["powers_w"]["converted_torque"],
            w["difference"],
            action,
            flush=True,
        )
        with patch.object(screen, "ADVANCE", CASE):
            driver = compile_offsets(session)
            events = []
            offsets = []
            ties = {}
            for dt, t in traces.items():
                e, o, z = screen.screen(dt, t, ref, driver)
                events.extend(e)
                offsets.extend(o)
                ties[str(dt)] = z
            persist(session / "events.json", events)
            save(session / "offsets.csv", offsets)
            persist(session / "ties.json", ties)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "grazing"
        and d["through_pitch"] == 171
        and d["additional_s"] <= 2300
        and digest(registration()) == digest(read(HERE / "plan.json"))
        and parent.version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(f"grazing-{len(d['receipts']):02}", d["additional_s"], run)
