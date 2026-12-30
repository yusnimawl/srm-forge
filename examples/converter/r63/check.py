"""Independent checks of the settled 150 A protection case."""

import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from .. import r58_envelope as envelope
from ..r48 import run as local
from ..r54_report import compare
from ..r55.run import cached
from ..r56.run import within
from ..r62 import run as pilot
from ..r62 import settle
from ..r62.run import (
    BASE,
    CASE,
    DEST,
    FOLDER,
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
    require,
    sha,
)

OUT = BASE / "m01-r63"
HERE = Path(__file__).parent
FINE = FOLDER / "refine150"
LOSS = FOLDER / "debit150-31"


def freeze():
    OUT.mkdir(exist_ok=True)
    with patch.object(envelope, "FOLDER", DEST):
        cases = envelope.freeze(282, [START + n * PITCH for n in (147, 210, 246, 282)])
    require(not (OUT / "freeze.json").exists(), "frozen")
    persist(OUT / "freeze.json", cases)
    persist(HERE / "plan.json", registration())
    print(len(cases))


def registration():
    require(
        digest(settle.registration()) == digest(read(settle.HERE / "settle.json")),
        "settle",
    )
    return {
        "last": 282,
        "from": 276,
        "spacing_ns": 5000,
        "freeze": sha(OUT / "freeze.json"),
        "parent": sha(settle.HERE / "settle.json"),
        "source": sha(Path(__file__)),
        "cap": 6200,
    }


def restore(session, guide, ctx, lib, ref, kernel, native, traces):
    m, _ = pilot.restore(guide, session, ctx, lib, ref, kernel, native)
    with patch.object(old, "cell", cached), patch.object(local, "cell", cached):
        for j in range(171, 277, 3):
            folder = DEST / str(end_ns(j))
            require((folder / "completed.json").exists(), "history")
            prefix = {
                k: traces[50][k][: end_ns(j - 3) // 50]
                for k in ("amps", "ns", "flux", "gates")
            }
            m = old.build(
                (None, None), folder, m, prefix, guide[50], end_ns(j), lambda: None
            )
    return m


def run(session):
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ctx = old.setup(PLAN)
    FINE.mkdir(exist_ok=True)
    with (
        checked(),
        patch.object(parent, "ADVANCE", CASE),
        patch.object(control, "CASE", CASE),
        patch.object(old, "CASE", CASE),
        patch.object(control, "recorded", parent.reference),
    ):
        guides = {
            dt: parent.reference(ref, dt, np.zeros((end_ns(282) // dt, 4)))
            for dt in (100, 50)
        }
        with patch.object(refine, "FOLDER", DEST):
            traces = {dt: refine.verified(276, dt) for dt in (100, 50)}
        m = restore(session, guides, ctx, lib, ref, kernel, native, traces)
        with patch.dict(PLAN, max_step_ns=5000):
            for j in range(277, 283):
                m = block(
                    session,
                    FINE / str(j),
                    end_ns(j),
                    m,
                    traces,
                    ctx,
                    guides[50],
                    lib,
                    ref,
                    kernel,
                    native,
                )
                print(j, flush=True)
        a, b = START + 276 * PITCH, START + 282 * PITCH
        fine = pair(traces, a, b)
        del traces
        with patch.object(refine, "FOLDER", DEST):
            baseline = pair({dt: refine.verified(282, dt) for dt in (100, 50)}, a, b)
        differences = {k: compare(baseline[k], fine[k]) for k in ("fine", "coarse")}
        persist(
            session / "comparison.json",
            {"refined": fine, "baseline": baseline, "differences": differences},
        )
        print(differences, flush=True)
        require(
            all(
                within(x)
                for x in (
                    fine["difference"],
                    baseline["difference"],
                    *differences.values(),
                )
            ),
            "refine",
        )


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "fine150"
        and d["through_pitch"] == 135
        and d["additional_s"] <= 6200
        and digest(registration()) == digest(read(HERE / "plan.json"))
        and parent.version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(f"fine150-{len(d['receipts']):02}", d["additional_s"], run)
