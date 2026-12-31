"""Halve the field placement limit for one mechanical revolution with new checks."""

import os
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r48 import run as local
from ..r48.plan import PLAN, digest, persist, read, require, sha
from ..r54_report import compare
from ..r55.run import cached, old, pair
from ..r56.run import within
from ..r57 import run as main
from ..r57.run import FOLDER, end_ns, guarded


def verified(j, dt):
    n = end_ns(j)
    f = FOLDER / str(n)
    data = read(f / f"{n}-{dt}.json")
    require(
        digest(data) == read(f / "completed.json")[str(dt)]
        and all(data["summary"]["checks"].values()),
        "metadata",
    )
    path = f / f"trace-{dt}.npz"
    require(sha(path) == data["trace"], "trace")
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


def restore(guide, traces, j):
    m, _ = main.restore(guide)
    with patch.object(old, "cell", cached), patch.object(local, "cell", cached):
        for p in range(21, j + 1, 3):
            start = end_ns(p - 3)
            prefix = {
                k: traces[50][k][: start // 50] for k in ("amps", "ns", "flux", "gates")
            }
            folder = FOLDER / str(end_ns(p))
            require((folder / "completed.json").exists(), "missing predecessor")
            m = old.build(
                (None, None), folder, m, prefix, guide, end_ns(p), lambda: None
            )
    return m


def run(session):
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    guide = old.recorded(ref, 50, np.zeros((end_ns(147) // 50, 4)))
    traces = {dt: verified(141, dt) for dt in (100, 50)}
    m = restore(guide, traces, 141)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ctx = old.setup(PLAN)
    with patch.dict(PLAN, max_step_ns=5000):
        for j in range(142, 148):
            folder = FOLDER / "refine" / str(j)
            folder.parent.mkdir(exist_ok=True)
            m = main.block(
                session,
                folder,
                end_ns(j),
                m,
                traces,
                ctx,
                guide,
                lib,
                ref,
                kernel,
                native,
            )
            print(j, flush=True)
    refined = pair(traces, end_ns(141), end_ns(147))
    baseline = pair(
        {dt: verified(147, dt) for dt in (100, 50)}, end_ns(141), end_ns(147)
    )
    differences = {k: compare(baseline[k], refined[k]) for k in ("fine", "coarse")}
    persist(
        session / "comparison.json",
        {"refined": refined, "baseline": baseline, "differences": differences},
    )
    print(differences, flush=True)
    require(
        all(
            within(x)
            for x in (
                refined["difference"],
                baseline["difference"],
                *differences.values(),
            )
        ),
        "refinement",
    )


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "refinement"
        and d["through_pitch"] == 147
        and d["additional_s"] <= 6500
        and version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"]
        and digest(main.registration()) == digest(read(main.HERE / "plan.json")),
        "registration",
    )
    guarded(f"refine-{len(d['receipts']):02}", d["additional_s"], run)
