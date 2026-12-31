"""Resume the registered r54 pulse without restarting the motor or its gate clocks."""

import os
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r48.plan import BASE, PITCH, PLAN, digest, persist, read, require, sha
from ..r48.windows import measure
from ..r54 import pilot as old
from ..r54_report import compare
from .guard import BASELINE, FOLDER, guarded

HERE = Path(__file__).parent
START = old.STOP
ENDS = [START + int(np.ceil(j * PITCH / 100)) * 100 for j in range(1, 7)]


def registration():
    require(
        digest(old.registration()) == digest(read(old.HERE / "plan.json")),
        "r54 registration",
    )
    return {
        "baseline": BASELINE,
        "archive": sha(BASE / "m01-r54/blocks.csv"),
        "previous": sha(old.HERE / "plan.json"),
        "grids": PLAN["eligible_grids"],
        "ends": ENDS,
        "start": START,
        "offset": 0,
        "budget": 2600,
        "sources": {p.name: sha(p) for p in sorted(HERE.glob("*.py"))},
    }


def cached(folder, label, key, work):
    require((folder / (label + ".json")).is_file(), "missing archived cell")
    return original_cell(folder, label, key, work)


def archive(guide):
    import csv

    from ..r48 import run

    with (BASE / "m01-r54/blocks.csv").open() as f:
        hashes = {
            (int(q["stop"]), int(q["dt"])): q["sha256"] for q in csv.DictReader(f)
        }
    previous = None
    traces = {50: None, 100: None}
    for end in old.ENDS:
        folder = old.FOLDER / str(end)
        require(
            (folder / "frozen.json").exists()
            and len(list(folder.glob("*-check.json")))
            == len(read(folder / "frozen.json")),
            "missing checks",
        )
        with patch.object(old, "cell", cached), patch.object(run, "cell", cached):
            previous = old.build(
                (None, None), folder, previous, traces[50], guide, end, lambda: None
            )
        for dt in (50, 100) if end == START else (50,):
            b = folder / f"trace-{dt}.npz"
            require(sha(b) == hashes[end, dt], "trace drift")
            with np.load(b) as z:
                traces[dt] = {k: z[k] for k in z.files}
    return previous, traces


original_cell = old.cell


def pair(traces, a, b):
    s = [measure([traces[dt]], a, b) for dt in (100, 50)]
    require(all(all(q["checks"].values()) for q in s), "window checks")
    return {"coarse": s[0], "fine": s[1], "difference": compare(*s)}


def run(session):
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    guide = old.recorded(ref, 50, np.zeros((ENDS[-1] // 50, 4)))
    previous, traces = archive(guide)
    ctx = old.setup(PLAN)
    for stop in ENDS:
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
            m = old.build(ctx, folder, previous, traces[50], guide, stop, check)
        for dt in (100, 50):
            traces[dt], summary = old.replay(m, dt, lib, ref, traces[dt], stop)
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
        previous = m
        print(
            stop,
            summary["powers_w"]["converted_torque"],
            summary["phase"]["peak_a"],
            flush=True,
        )
    windows = [pair(traces, START + i * PITCH, START + (i + 3) * PITCH) for i in (0, 3)]
    persist(session / "windows.json", windows)
    for w in windows:
        print(w["fine"]["powers_w"]["converted_torque"], w["difference"], flush=True)


if __name__ == "__main__":
    require(
        digest(registration()) == digest(read(HERE / "plan.json"))
        and version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    h = read(Path(os.environ["HOLD"]))
    d = h["extension55"]
    guarded(
        f"extension-{len(d['receipts']):02}",
        int(d["prior_s"] + 2600 - h["cost_s"]),
        run,
    )
