"""Register the 150 A controller's windows relative to its pitch-147 firing change."""

import os
import shutil
from pathlib import Path
from unittest.mock import patch

import numpy as np

from .. import r57_loss
from ..r49.report import save
from ..r57.offset import check_driver, compile_offsets
from . import run as pilot
from .run import (
    CASE,
    DEST,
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
    require,
    sha,
)

HERE = Path(__file__).parent
ORIGIN = 147
BOUNDARIES = (63, 99, 135)
STOPS = (51, 63, 81, 99, 117, 135)


def registration():
    require(digest(pilot.registration()) == digest(read(HERE / "plan.json")), "parent")
    return {
        "origin": ORIGIN,
        "windows": BOUNDARIES,
        "batches": STOPS,
        "step": 3,
        "cap_s": 9900,
        "pilot": sha(HERE / "plan.json"),
        "driver": sha(Path(__file__)),
        "loss": sha(Path(r57_loss.__file__)),
        "switch_ns": parent.SWITCH,
    }


def clock(j):
    return end_ns(ORIGIN + j)


def check_schedule(start, stop):
    require(
        stop in STOPS
        and start == ((33,) + STOPS)[STOPS.index(stop)]
        and stop - start <= 18
        and stop <= 180,
        "batch range",
    )


def batch(session):
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    end = d["through_pitch"]
    start = ((33,) + STOPS)[STOPS.index(end)]
    check_schedule(start, end)
    lib = old.bridge(session)
    ref = old.compile_bridge(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ctx = old.setup(PLAN)
    with (
        checked(),
        patch.object(parent, "ADVANCE", CASE),
        patch.object(control, "CASE", CASE),
        patch.object(old, "CASE", CASE),
        patch.object(control, "recorded", parent.reference),
    ):
        guides = {
            dt: parent.reference(ref, dt, np.zeros((clock(end) // dt, 4)))
            for dt in (100, 50)
        }
        m, traces = pilot.restore(guides, session, ctx, lib, ref, kernel, native)
        results = []
        last = pair(traces, START + 165 * PITCH, START + 168 * PITCH)
        for j in range(24, end + 1, 3):
            stop = clock(j)
            folder = DEST / str(stop)
            require(
                (folder / "completed.json").exists() or j > start, "missing checkpoint"
            )
            require(shutil.disk_usage(DEST).free > 16 * 2**30, "disk reserve")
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
            a = ORIGIN + j
            w = pair(traces, START + (a - 3) * PITCH, START + a * PITCH)
            action = evaluate(last, w)
            results.append({"end": stop, "action": action, **w})
            if j > start:
                persist(session / "windows.json", results)
                print(
                    a,
                    w["fine"]["powers_w"]["converted_torque"],
                    max(w["fine"]["phase"]["peak_a"]),
                    w["difference"],
                    action,
                    flush=True,
                )
            require(action != "refine grid", "grid")
            for k in ("fine", "coarse"):
                s = w[k]
                require(
                    max(s["phase"]["peak_a"]) < CASE.limit
                    and max(s["phase"]["rms_a"]) <= 2 * 3.010992097996321 * 20
                    and all(max(s["devices"][key]["rms_a"]) <= 100 for key in "UL"),
                    "current review",
                )
            last = w


def ledger(session):
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    end = d["through_pitch"]
    with (
        checked(),
        patch.object(r57_loss, "FOLDER", DEST),
        patch.object(r57_loss, "START", START + ORIGIN * PITCH),
        patch.object(r57_loss, "end_ns", clock),
        patch.object(parent, "ADVANCE", CASE),
    ):
        r57_loss.run(session)
        ref = old.compile_bridge(session)
        driver = compile_offsets(session)
        offsets = []
        for dt in (50, 100):
            t = r57_loss.verified_trace(clock(end), dt)
            with np.load(DEST / str(clock(end)) / f"trace-{dt}.npz") as a:
                duty = a["duty"]
            require(
                not (duty == 0).any()
                and np.array_equal(
                    parent.reference(ref, dt, t["prior_amps"]), t["gates"]
                ),
                "unclamped C",
            )
            offsets.extend(check_driver(driver, dt, duty, t["gates"], t["voltage"]))
            del t
        save(session / "offsets.csv", offsets)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    end = d["through_pitch"]
    study = d["purpose"] == "settle150" and end in STOPS and d["additional_s"] <= 9900
    debit = (
        d["purpose"] == "debit150"
        and (end, d["loss_pitches"]) in [(33, 3), (135, 36)]
        and d["additional_s"] <= 450
    )
    require(
        (study or debit)
        and digest(registration()) == digest(read(HERE / "settle.json"))
        and parent.version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(
        f"{d['purpose']}-{len(d['receipts']):02}",
        d["additional_s"],
        batch if study else ledger,
    )
