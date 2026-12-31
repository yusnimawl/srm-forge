"""One guarded spinning start. Field placement is only a guide for the two replays."""

import os
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r5.field import setup
from ..r14.bridge import bridge
from ..r26.cholesky import Symmetric
from ..r28.field import sample
from ..r28.run import verify
from ..r31.plan import STEP, request
from ..r47 import model as startup
from ..r48 import model, refine
from ..r48.plan import PLAN, ROOT, digest, generate, persist, read, require, sha
from ..r48.run import cell, validate
from ..r51.fast import compile_kernel, variant
from ..r52.profile import compile_residual, optimized
from ..r53.control import compile_bridge
from ..static_batch import provenance
from .guard import FOLDER, guarded
from .replay import CASE, STOP, recorded, replay

ENDS = [475000, 925000, 1375000, 1900000, STOP]
HERE = Path(__file__).parent


def registration():
    sources = [
        *HERE.glob("*.py"),
        *(HERE.parent / "r53").glob("*.c"),
        HERE.parent / "r53/control.py",
        HERE.parent / "r51/fast.py",
        HERE.parent / "r51/assemble.c",
        HERE.parent / "r52/profile.py",
        HERE.parent / "r52/residual.c",
    ]
    require(digest(generate()) == digest(PLAN), "baseline")
    return {
        "baseline": digest(PLAN),
        "control": asdict(CASE),
        "offset": 0,
        "ends_ns": ENDS,
        "grids_ns": [100, 50],
        "budget_s": 3600,
        "sources": {str(p.relative_to(ROOT)): sha(p) for p in sorted(sources)},
    }


def direct(ctx, folder, key):
    def solve():
        diag = key.copy()
        sample(ctx, q=diag, initial=None, diag=diag)
        verify(diag)
        return diag

    row = cell(folder, "field-" + digest(key), key, solve)
    verify(row)
    return row


def crossing(gates, a, b, start, end):
    events = []
    for k, g in enumerate(gates):
        if g == 0:
            continue
        level = CASE.limit - (g == 1)
        if (g == 3 and b[k] >= level) or (g == 1 and b[k] <= level):
            fraction = (
                0
                if (g == 3 and a[k] >= level) or (g == 1 and a[k] <= level)
                else (level - a[k]) / (b[k] - a[k])
            )
            t = (
                start
                + int(np.ceil(fraction * (end - start) / 50 - 1e-10)) * 50
                + (200 if g == 3 else 600)
            )
            events.append((t, k))
    return min(events, default=(end, None))


def place(ctx, folder, open_gates, prior, stop, check):
    start = 600 if prior is None else int(prior["ns"][-1])
    prev = (
        {"end": start, "amps": np.zeros(4), "psi": np.zeros(4)}
        if prior is None
        else {"end": start, "amps": prior["amps"][-1], "psi": prior["flux"][-1]}
    )
    gates = open_gates[start // 50].copy()
    if prior is not None:
        gates[prior["gates"][-1] == 1] = 1
    edges = 50 * (1 + np.flatnonzero((open_gates[1:] != open_gates[:-1]).any(axis=1)))
    rows = []
    for boundary in [*map(int, edges[(edges > start) & (edges < stop)]), stop]:
        while start < boundary:
            check()
            end = min(boundary, start + PLAN["max_step_ns"])

            def trial(end, start=start, prev=prev):
                q = {
                    "start": start,
                    "end": end,
                    "gates": gates.tolist(),
                    "v": np.choose(gates, [-297, -2, 0, 293]).tolist(),
                    "duty": np.choose(gates, [-1, 0, 0, 1]).tolist(),
                    "theta": refine.coordinate(end),
                }
                return direct(ctx, folder, request(prev, q))

            row = trial(end)
            t, k = crossing(gates, prev["amps"], row["amps"], start, end)
            if t < end:
                row = trial(t)
            if k is not None and t <= end:
                gates[k] = 4 - gates[k]
            rows.append(row)
            start = row["end"]
            prev = row
        if boundary < stop:
            change = open_gates[start // 50] != open_gates[start // 50 - 1]
            gates[change] = open_gates[start // 50, change]
    return rows


def build(ctx, folder, previous, prefix, guide, stop, check):
    rows = place(ctx, folder, guide, prefix, stop, check)
    if previous is None:
        with patch.object(startup, "START", 0), patch.object(startup, "ON", 600):
            m = startup.chart(rows)
        freeze = startup.freeze
    else:
        m = model.chart(previous, prefix["amps"][-1], rows)
        freeze = model.freeze
    probes = freeze(m)
    active = folder
    for turn in range(13):
        check()
        todo = sum(not (active / (p["label"] + ".spent")).exists() for p in probes)
        require(
            len(list(folder.rglob("*.spent"))) + todo <= PLAN["max_attempts"],
            "field count",
        )
        failed = validate(ctx, active, probes, check)
        if not failed:
            return m
        require(len(failed) <= 5 and turn < 12, "probe failures")
        active = folder / f"refine-{turn + 1:02}"
        active.mkdir(exist_ok=True)
        touched = []
        for a in sorted(failed, reverse=True):
            check()
            j = refine.segment(m, a)
            key = refine.anchor(m, j, rows)
            r = direct(ctx, active, key)
            touched.append(tuple(m.x[j : j + 2]))
            refine.patch(m, j, r)
        probes = [
            q for q in freeze(m) if any(a < q["tick"] * STEP < b for a, b in touched)
        ]
        require(len(probes) == 2 * len(touched), "children")
    raise ValueError("repair limit")


def run(session):
    kernel = compile_kernel(session)
    native = compile_residual(session)
    reference = compile_bridge(session)
    guide = recorded(reference, 50, np.zeros((STOP // 50, 4)))
    lib = bridge(session)
    ctx = setup(PLAN)
    traces = {dt: None for dt in PLAN["eligible_grids"]}
    previous = None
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
            patch.object(Symmetric, "residual", optimized(native)),
            variant("fused", kernel),
        ):
            m = build(ctx, folder, previous, traces[50], guide, stop, check)
        for dt in list(traces):
            traces[dt], summary = replay(m, dt, lib, reference, traces[dt], stop)
            b = folder / f"trace-{dt}.npz"
            if b.exists():
                with np.load(b) as z:
                    require(
                        all(np.array_equal(z[k], v) for k, v in traces[dt].items()),
                        "trace drift",
                    )
            else:
                with b.open("xb") as f:
                    np.savez(f, **traces[dt])
            persist(
                session / f"{stop}-{dt}.json", {"summary": summary, "trace": sha(b)}
            )
            print(
                stop,
                dt,
                summary["powers_w"]["converted_torque"],
                summary["closure_w"]["total"],
                flush=True,
            )
        previous = m


if __name__ == "__main__":
    require(
        digest(registration()) == digest(read(HERE / "plan.json"))
        and version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and provenance()["versions"] == PLAN["versions"],
        "registration",
    )
    h = read(Path(os.environ["HOLD"]))
    d = h["pilot54"]
    budget = int(d["prior_s"] + 3600 - h["cost_s"])
    guarded(f"pilot-{len(d['receipts']):02}", budget, run)
