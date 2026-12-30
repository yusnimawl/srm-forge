"""Continue the earlier-on command above the grazing threshold with explicit protection."""

import csv
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r53.control import Case
from ..r61 import run as previous
from ..r61.run import (
    ADVANCE,
    BASE,
    FOLDER,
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
    require,
    sha,
)

HERE = Path(__file__).parent
DEST = FOLDER / "advance-150"
LIMIT = 150.0
FORK = 168
LAST = 180


@dataclass(frozen=True)
class Trial(Case):
    def vector(self, step):
        require(
            self.limit == LIMIT
            and asdict(replace(self, limit=ADVANCE.limit)) == asdict(ADVANCE),
            "only trip",
        )
        v = ADVANCE.vector(step)
        require(v[18] == ADVANCE.limit, "C ABI")
        v[18] = self.limit
        return v


CASE = Trial(**asdict(replace(ADVANCE, limit=LIMIT)))


def registration():
    require(
        digest(previous.registration()) == digest(read(previous.HERE / "plan.json")),
        "parent",
    )
    return {
        "case": asdict(CASE),
        "shared_through": FORK,
        "stop": LAST,
        "step": 3,
        "cap": 6200,
        "parent": sha(previous.HERE / "plan.json"),
        "evidence": {
            f: sha(BASE / "m01-r61" / f)
            for f in ("blocks.csv", "comparison.json", "split.json")
        },
        "source": sha(Path(__file__)),
        "previous": sha(previous.HERE / "run.py"),
    }


def validate_prefix(t, guide):
    require(
        t["amps"].max() < previous.LIMIT
        and not (t["duty"] == 0).any()
        and np.array_equal(t["gates"], guide[: len(t["gates"])]),
        "pre-trip history",
    )


def restore(guides, session, ctx, lib, ref, kernel, native):
    with patch.object(refine, "FOLDER", parent.DEST):
        traces = {dt: refine.verified(156, dt) for dt in (100, 50)}
    m = previous.resume(guides, traces)
    with (BASE / "m01-r61/blocks.csv").open() as f:
        hashes = {
            (int(r["end_ns"]), int(r["dt"])): r["trace"] for r in csv.DictReader(f)
        }
    for j in range(159, FORK + 1, 3):
        stop = end_ns(j)
        folder = previous.DEST / str(stop)
        require(
            (folder / "completed.json").exists()
            and all(
                read(folder / f"{stop}-{dt}.json")["trace"] == hashes[stop, dt]
                for dt in traces
            ),
            "archive",
        )
        m = block(
            session, folder, stop, m, traces, ctx, guides[50], lib, ref, kernel, native
        )
    for dt, t in traces.items():
        validate_prefix(t, guides[dt])
    return m, traces


def run(session):
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ctx = old.setup(PLAN)
    DEST.mkdir(exist_ok=True)
    with (
        checked(),
        patch.object(parent, "ADVANCE", CASE),
        patch.object(control, "CASE", CASE),
        patch.object(old, "CASE", CASE),
        patch.object(control, "recorded", parent.reference),
    ):
        guides = {
            dt: parent.reference(ref, dt, np.zeros((end_ns(LAST) // dt, 4)))
            for dt in (100, 50)
        }
        m, traces = restore(guides, session, ctx, lib, ref, kernel, native)
        last = pair(traces, START + (FORK - 3) * PITCH, START + FORK * PITCH)
        results = []
        for j in range(FORK + 3, LAST + 1, 3):
            stop = end_ns(j)
            m = block(
                session,
                DEST / str(stop),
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
            if action != "building":
                break
            last = w


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "advance-150"
        and d["through_pitch"] == LAST
        and d["additional_s"] <= 6200
        and digest(registration()) == digest(read(HERE / "plan.json"))
        and parent.version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(f"margin-{len(d['receipts']):02}", d["additional_s"], run)
