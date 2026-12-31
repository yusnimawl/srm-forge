"""Three-pitch blocks, stopping at a grid disagreement or a stable diagnostic pair."""

import os
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r48 import run as local
from ..r48.plan import BASE, PITCH, PLAN, digest, persist, read, require, sha
from ..r54_report import compare
from ..r55 import run as previous
from ..r55.run import START, old, pair
from .guard import BASELINE, FOLDER, guarded

HERE = Path(__file__).parent
ENDS = [START + int(np.ceil(j * PITCH / 100)) * 100 for j in range(9, 19, 3)]


def registration():
    require(
        digest(previous.registration()) == digest(read(previous.HERE / "plan.json")),
        "prefix",
    )
    return {
        "base": BASELINE,
        "archive": sha(BASE / "m01-r55/blocks.csv"),
        "previous": sha(previous.HERE / "plan.json"),
        "ends": ENDS,
        "grids_ns": [100, 50],
        "budget_s": 5400,
        "offset": 0,
        "sources": {p.name: sha(p) for p in sorted(HERE.glob("*.py"))},
    }


def restore(guide):
    import csv

    with (BASE / "m01-r55/blocks.csv").open() as f:
        hashes = {
            (int(q["end_ns"]), int(q["dt"])): q["trace"] for q in csv.DictReader(f)
        }
    m, traces = previous.archive(guide)
    for end in previous.ENDS:
        folder = previous.FOLDER / str(end)
        require(
            (folder / "frozen.json").exists()
            and len(list(folder.glob("*-check.json")))
            == len(read(folder / "frozen.json")),
            "missing checks",
        )
        with (
            patch.object(old, "cell", previous.cached),
            patch.object(local, "cell", previous.cached),
        ):
            m = old.build((None, None), folder, m, traces[50], guide, end, lambda: None)
        for dt in (100, 50) if end == previous.ENDS[-1] else (50,):
            b = folder / f"trace-{dt}.npz"
            require(sha(b) == hashes[end, dt], "trace drift")
            with np.load(b) as z:
                traces[dt] = {k: z[k] for k in z.files}
    return m, traces


def within(diff):
    return (
        diff["peak_a"] <= 1 and diff["rms_a"] <= 0.5 and diff["conversion_span_w"] <= 50
    )


def evaluate(last, current):
    if not within(current["difference"]):
        return "refine grid"
    return (
        "check settling"
        if all(within(compare(last[k], current[k])) for k in ("fine", "coarse"))
        else "building"
    )


def replay(session, model, dt, lib, ref, traces, stop):
    try:
        return old.replay(model, dt, lib, ref, traces[dt], stop)
    except (ValueError, np.linalg.LinAlgError) as e:
        tb = e.__traceback__
        while tb and tb.tb_frame.f_code != old.replay.__code__:
            tb = tb.tb_next
        if tb:
            d = tb.tb_frame.f_locals
            evidence = {
                k: d[k]
                for k in (
                    "ns",
                    "dt",
                    "i",
                    "flux",
                    "v",
                    "gates",
                    "target",
                    "M",
                    "res",
                    "x",
                    "pivots",
                    "active",
                    "distance",
                )
                if k in d
            }
            if "j" in d:
                j = d["j"]
                evidence.update(angle=d["t"][j], matrix=d["H"][j], center=d["u"][j])
            persist(
                session / f"rejected-{dt}.json", {"reason": str(e), "state": evidence}
            )
        raise


def run(session):
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    guide = old.recorded(ref, 50, np.zeros((ENDS[-1] // 50, 4)))
    m, traces = restore(guide)
    ctx = old.setup(PLAN)
    last = pair(traces, START + 3 * PITCH, START + 6 * PITCH)
    results = []
    for j, stop in enumerate(ENDS, 3):
        folder = FOLDER / str(stop)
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
        ):
            m = old.build(ctx, folder, m, traces[50], guide, stop, check)
        for dt in (100, 50):
            traces[dt], summary = replay(session, m, dt, lib, ref, traces, stop)
            path = folder / f"trace-{dt}.npz"
            if path.exists():
                with np.load(path) as z:
                    require(
                        all(np.array_equal(z[k], v) for k, v in traces[dt].items()),
                        "trace drift",
                    )
            else:
                tmp = session / f"{stop}-{dt}.npz"
                with tmp.open("xb") as f:
                    np.savez(f, **traces[dt])
                tmp.rename(path)
            persist(
                session / f"{stop}-{dt}.json", {"summary": summary, "trace": sha(path)}
            )
        w = pair(traces, START + (3 * j - 3) * PITCH, START + 3 * j * PITCH)
        action = evaluate(last, w)
        results.append({"end": stop, "action": action, **w})
        persist(session / "windows.json", results)
        print(
            stop,
            w["fine"]["powers_w"]["converted_torque"],
            w["difference"],
            max(w["fine"]["phase"]["peak_a"]),
            action,
            flush=True,
        )
        if action != "building":
            break
        last = w


if __name__ == "__main__":
    require(
        digest(registration()) == digest(read(HERE / "plan.json"))
        and version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    h = read(Path(os.environ["HOLD"]))
    d = h["buildup56"]
    guarded(
        f"batch-{len(d['receipts']):02}", int(d["prior_s"] + 5400 - h["cost_s"]), run
    )
