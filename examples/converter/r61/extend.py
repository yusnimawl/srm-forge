"""Extend by one verified block at the same threshold, then account for shaft debits."""

import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from .. import r57_loss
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


def run(session):
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ctx = old.setup(PLAN)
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
        last = pair(traces, START + 153 * PITCH, START + 156 * PITCH)
        results = []
        for j in range(159, 172, 3):
            stop = end_ns(j)
            folder = DEST / str(stop)
            require(j == 171 or (folder / "completed.json").exists(), "previous block")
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
            w = pair(traces, START + (j - 3) * PITCH, START + j * PITCH)
            action = evaluate(last, w)
            results.append({"end": stop, "action": action, **w})
            persist(session / "windows.json", results)
            print(
                j,
                w["fine"]["powers_w"]["converted_torque"],
                max(w["fine"]["phase"]["peak_a"]),
                w["difference"],
                action,
                flush=True,
            )
            require(action != "refine grid", "refine grid")
            last = w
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
            if events:
                save(session / "clamps.csv", events)
            persist(session / "events.json", events)
            save(session / "offsets.csv", offsets)
            persist(session / "ties.json", ties)
        with patch.object(r57_loss, "FOLDER", DEST):
            r57_loss.run(session)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "first-trip"
        and d["through_pitch"] == 171
        and d["additional_s"] <= 2000
        and d["loss_pitches"] == 3
        and digest(registration()) == digest(read(HERE / "plan.json"))
        and parent.version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(f"trip-{len(d['receipts']):02}", d["additional_s"], run)
