"""Diagnose the grazing event on independent 50 ns and 100 ns field histories."""

import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from .. import r57_loss
from ..r48.plan import sha
from ..r49.report import save
from ..r56.run import replay, within
from ..r57.offset import check_driver, compile_offsets
from ..r57.run import sampler
from .grazing import EDGE, TARGET, dense
from .pending import Placement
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


def expand(g, dt, stop):
    require(dt in (50, 100) and len(g) * dt >= stop, "clock")
    return np.repeat(g[: stop // dt], dt // 50, axis=0)


def run(session):
    pending = read(session / "reserved.json")["batch"].startswith("pending-")
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    driver = compile_offsets(session)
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
        for j in (159, 162, 165, 168):
            stop = end_ns(j)
            folder = DEST / str(stop)
            require((folder / "completed.json").exists(), "history")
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
        stop = end_ns(169)
        offsets = []
        results = []
        for dt in (50, 100):
            folder = TARGET / (str(stop) if dt == 50 else "coarse")
            if pending:
                folder = TARGET / f"pending-{dt}"
            folder.mkdir(exist_ok=True)

            def check(folder=folder):
                require(
                    not (session / "pause").exists()
                    and len(list(folder.rglob("*.spent"))) < PLAN["max_attempts"],
                    "pause or cap",
                )

            with (
                patch.object(old.Symmetric, "residual", old.optimized(native)),
                old.variant("fused", kernel),
                patch.object(old, "sample", sampler(ctx)),
                patch.object(old, "place", dense),
                patch.object(
                    old, "crossing", Placement(dt).crossing if pending else old.crossing
                ),
            ):
                local = old.build(
                    ctx,
                    folder,
                    m,
                    traces[dt],
                    expand(guides[dt], dt, stop),
                    stop,
                    check,
                )
            t, w = replay(session, local, dt, lib, ref, traces, stop)
            traces[dt] = t
            offsets.extend(
                check_driver(driver, dt, t["duty"], t["gates"], t["voltage"])
            )
            a, b = (EDGE - 3000) // dt, (EDGE + 4000) // dt
            rows = [
                {
                    "ns": n * dt,
                    "amps_c": t["prior_amps"][n, 2],
                    "duty_c": t["duty"][n, 2],
                    "gate_c": t["gates"][n, 2],
                    "gate_b": t["gates"][n, 1],
                    "distance_a": t["distance_a"][n],
                }
                for n in range(a, b)
            ]
            save(session / f"approach-{dt}.csv", rows)
            file = session / f"trace-{dt}.npz"
            with file.open("xb") as f:
                np.savez(f, **t)
            r = {
                "dt": dt,
                "trace": sha(file),
                "max_a": max(q["amps_c"] for q in rows),
                "trip": any(q["duty_c"] == 0 for q in rows),
                "radius_a": t["distance_a"].max(),
                "timing_ns": w["gates"]["max_delay_ns"],
                "residual_w": w["closure_w"]["total"],
            }
            print(r, flush=True)
            results.append(r)
            persist(session / "split.json", results)
        save(session / "offsets.csv", offsets)
        w = pair(traces, START + 168 * PITCH, START + 169 * PITCH)
        w["agree"] = (
            within(w["difference"]) and results[0]["trip"] == results[1]["trip"]
        )
        print(w["difference"], w["agree"], flush=True)
        persist(session / "comparison.json", w)


def loss(session):
    with checked(), patch.object(r57_loss, "FOLDER", DEST):
        r57_loss.run(session)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        (
            (
                d["purpose"] in ("split", "pending")
                and d["through_pitch"] == 171
                and d["additional_s"] <= 1600
            )
            or (
                d["purpose"] == "ledger135"
                and d["through_pitch"] == 168
                and d["loss_pitches"] == 3
                and d["additional_s"] <= 300
            )
        )
        and digest(registration()) == digest(read(HERE / "plan.json"))
        and parent.version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(
        f"{d['purpose']}-{len(d['receipts']):02}",
        d["additional_s"],
        run if d["purpose"] in ("split", "pending") else loss,
    )
