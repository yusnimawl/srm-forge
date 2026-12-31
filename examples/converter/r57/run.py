"""Continue the event-controlled case, saving regional flux without additional FE work."""

import gc
import os
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r48 import run as local
from ..r48.plan import BASE, PITCH, PLAN, digest, persist, read, require, sha
from ..r48.refine import STEP, coordinate
from ..r50.iron import curl, regions
from ..r55.run import START, cached, old, pair
from ..r56 import run as prior
from .guard import BASELINE, FOLDER, guarded

HERE = Path(__file__).parent


def end_ns(j):
    n = START + int(np.ceil(j * PITCH / 100)) * 100
    while coordinate(n) / STEP * STEP != coordinate(n):
        n += 100
    return n


def registration():
    require(
        digest(prior.registration()) == digest(read(prior.HERE / "plan.json")), "prefix"
    )
    files = [
        *HERE.glob("*.py"),
        *HERE.glob("*.c"),
        HERE.parent / "r50/iron.py",
        HERE.parent / "r54_report.py",
    ]
    return {
        "base": BASELINE,
        "prefix": sha(BASE / "m01-r56/blocks.csv"),
        "parent": sha(prior.HERE / "plan.json"),
        "grids_ns": [100, 50],
        "offset": 0,
        "case": "compare_clamp",
        "first": 21,
        "step": 3,
        "last": 180,
        "max_batch_s": 12000,
        "sources": {p.name: sha(p) for p in sorted(files)},
    }


def restore(guide):
    import csv

    with (BASE / "m01-r56/blocks.csv").open() as f:
        hashes = {
            (int(q["end_ns"]), int(q["dt"])): q["trace"] for q in csv.DictReader(f)
        }
    m, traces = prior.restore(guide)
    for end in prior.ENDS:
        folder = prior.FOLDER / str(end)
        require(
            (folder / "frozen.json").exists()
            and len(list(folder.glob("*-check.json")))
            == len(read(folder / "frozen.json")),
            "missing checks",
        )
        with patch.object(old, "cell", cached), patch.object(local, "cell", cached):
            m = old.build((None, None), folder, m, traces[50], guide, end, lambda: None)
        for dt in (100, 50) if end == prior.ENDS[-1] else (50,):
            b = folder / f"trace-{dt}.npz"
            require(sha(b) == hashes[end, dt], "trace drift")
            with np.load(b) as z:
                traces[dt] = {k: z[k] for k in z.files}
    return m, traces


def sampler(ctx):
    records = list(regions(ctx[0], ctx[1].machine))
    points = np.concatenate([r["points"] for r in records])
    nodes = np.concatenate([r["tri"] for r in records])
    sample = old.sample

    def capture(ctx, q, initial, diag):
        V = sample(ctx, q, initial, diag)
        b = curl(points, V[nodes, 0])
        require(b.shape == (1024, 2) and np.isfinite(b).all(), "regional flux")
        diag["regional_b"] = b.reshape(4, 256, 2).tolist()
        return V

    return capture


def block(session, folder, stop, model, traces, ctx, guide, lib, ref, kernel, native):
    count = 0

    def check():
        nonlocal count
        require(
            not (session / "pause").exists()
            and len(list(folder.rglob("*.spent"))) < PLAN["max_attempts"],
            "pause or cap",
        )
        count += 1
        if count % 12 == 0:
            gc.collect()

    checkpoint = folder / "completed.json"
    folder.mkdir(exist_ok=True)
    with (
        patch.object(old.Symmetric, "residual", old.optimized(native)),
        old.variant("fused", kernel),
        patch.object(old, "sample", sampler(ctx)),
    ):
        if checkpoint.exists():
            with patch.object(old, "cell", cached), patch.object(local, "cell", cached):
                model = old.build(ctx, folder, model, traces[50], guide, stop, check)
        else:
            model = old.build(ctx, folder, model, traces[50], guide, stop, check)
    gc.collect()
    evidence = {}
    for dt in (100, 50):
        path = folder / f"trace-{dt}.npz"
        meta = folder / f"{stop}-{dt}.json"
        if checkpoint.exists():
            r = read(meta)
            require(
                digest(r) == read(checkpoint)[str(dt)]
                and sha(path) == r["trace"]
                and all(r["summary"]["checks"].values()),
                "resume",
            )
            with np.load(path) as z:
                traces[dt] = {k: z[k] for k in z.files}
            continue
        traces[dt], summary = prior.replay(session, model, dt, lib, ref, traces, stop)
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
        r = {"summary": summary, "trace": sha(path)}
        if meta.exists():
            require(digest(read(meta)) == digest(r), "metadata drift")
        else:
            persist(meta, r)
        evidence[str(dt)] = digest(r)
    if evidence:
        persist(checkpoint, evidence)
    return model


def run(session):
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    guide = old.recorded(ref, 50, np.zeros((end_ns(d["through_pitch"]) // 50, 4)))
    model, traces = restore(guide)
    ctx = old.setup(PLAN)
    last = pair(traces, START + 15 * PITCH, START + 18 * PITCH)
    results = []
    for j in range(21, d["through_pitch"] + 1, 3):
        stop = end_ns(j)
        folder = FOLDER / str(stop)
        saved = (folder / "completed.json").exists()
        model = block(
            session, folder, stop, model, traces, ctx, guide, lib, ref, kernel, native
        )
        w = pair(traces, START + (j - 3) * PITCH, START + j * PITCH)
        action = prior.evaluate(last, w)
        results.append({"end": stop, "action": action, **w})
        persist(session / "windows.json", results)
        print(
            j,
            w["fine"]["powers_w"]["converted_torque"],
            w["difference"],
            max(w["fine"]["phase"]["peak_a"]),
            action,
            flush=True,
        )
        if action == "refine grid" or (
            action == "check settling" and not saved and d["diagnostic"]
        ):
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
    d = h["campaign57"]
    guarded(f"batch-{len(d['receipts']):02}", int(d["additional_s"]), run)
