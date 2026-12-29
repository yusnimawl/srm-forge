"""Test a higher trip only where the original comparator has demonstrably acted."""

import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r48 import run as local
from ..r48.plan import BASE, PLAN, digest, persist, read, require, sha
from ..r53.control import Case
from ..r55.run import PITCH, START, cached, old, pair
from ..r56.run import evaluate
from ..r57.run import FOLDER, block, end_ns, guarded
from ..r59 import refine
from ..r60 import run as parent
from ..r60.edges import checked
from ..r60.run import ADVANCE, control

HERE = Path(__file__).parent
DEST = FOLDER / "advance-135"
LIMIT = 135.0
FORK = 156


@dataclass(frozen=True)
class HigherTrip(Case):
    def vector(self, step):
        require(
            self.limit == LIMIT
            and asdict(replace(self, limit=ADVANCE.limit)) == asdict(ADVANCE),
            "only trip",
        )
        v = ADVANCE.vector(step)
        require(v[18] == ADVANCE.limit, "C ABI")
        v[18] = LIMIT
        return v


CASE = HigherTrip(**asdict(replace(ADVANCE, limit=LIMIT)))


def registration():
    require(
        digest(parent.registration()) == digest(read(parent.HERE / "plan.json")),
        "parent",
    )
    return {
        "case": asdict(CASE),
        "parent": sha(parent.HERE / "plan.json"),
        "shared_through": FORK,
        "first": 159,
        "last": 168,
        "step": 3,
        "max_s": 6200,
        "threshold_evidence": sha(BASE / "m01-r60/clamps.csv"),
        "shared_traces": sha(BASE / "m01-r60/blocks.csv"),
        "sources": {
            f.name: sha(f) for f in [Path(__file__), *sorted(parent.HERE.glob("*.py"))]
        },
    }


def resume(guide, dt_traces):
    import csv

    with (BASE / "m01-r60/blocks.csv").open() as f:
        hashes = {
            (int(r["end_ns"]), int(r["dt"])): r["trace"] for r in csv.DictReader(f)
        }
    for dt, t in dt_traces.items():
        path = parent.DEST / str(end_ns(FORK)) / f"trace-{dt}.npz"
        require(
            sha(path) == hashes[end_ns(FORK), dt]
            and t["amps"].max() < ADVANCE.limit
            and np.array_equal(t["gates"], guide[dt][: len(t["gates"])])
            and not (t["duty"] == 0).any(),
            "shared unclamped trajectory",
        )
    m = refine.restore(guide[50], dt_traces, 147)
    with patch.object(old, "cell", cached), patch.object(local, "cell", cached):
        for j in range(150, FORK + 1, 3):
            prefix = {
                k: dt_traces[50][k][: end_ns(j - 3) // 50]
                for k in ("amps", "ns", "flux", "gates")
            }
            folder = parent.DEST / str(end_ns(j))
            require((folder / "completed.json").exists(), "shared history")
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
    with patch.object(refine, "FOLDER", parent.DEST):
        traces = {dt: refine.verified(FORK, dt) for dt in (100, 50)}
    DEST.mkdir(exist_ok=True)
    with (
        checked(),
        patch.object(parent, "ADVANCE", CASE),
        patch.object(control, "CASE", CASE),
        patch.object(old, "CASE", CASE),
        patch.object(control, "recorded", parent.reference),
    ):
        guides = {
            dt: parent.reference(ref, dt, np.zeros((end_ns(168) // dt, 4)))
            for dt in (100, 50)
        }
        m = resume(guides, traces)
        last = pair(traces, START + (FORK - 3) * PITCH, START + FORK * PITCH)
        results = []
        for j in range(159, 169, 3):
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
        d["purpose"] == "advance-135"
        and d["through_pitch"] == 168
        and d["additional_s"] <= 6200
        and digest(registration()) == digest(read(HERE / "plan.json"))
        and parent.version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    guarded(f"higher-{len(d['receipts']):02}", d["additional_s"], run)
