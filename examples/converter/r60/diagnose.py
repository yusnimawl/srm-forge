"""Reconstruct rejected gates from verified field cells without dispatching new FE."""

import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r48 import run as local
from ..r48.plan import digest, persist, read, require
from ..r55.run import cached
from ..r59 import refine
from . import run as trial
from .run import ADVANCE, DEST, control, end_ns, guarded, old, reference, restore


def transitions(v, dt, initial):
    x, k = np.nonzero(
        np.diff(v.astype(float), axis=0, prepend=np.full((1, 4), initial))
    )
    return [[int(n * dt), int(p), int(v[n, p])] for n, p in zip(x, k, strict=True)]


def differences(t, dt):
    observed = transitions(t["gates"], dt, 0)
    ideal = t["expected"].tolist()
    commands = transitions(t["duty"], dt, -1)
    events = []
    for phase in range(4):
        a, b = [[r for r in seq if r[1] == phase] for seq in (observed, ideal)]
        for x, y in zip(a, b):
            if x[2] != y[2] or not -1e-5 <= x[0] - y[0] <= dt + 1e-5:
                stamp = min(x[0], y[0])
                events.append(
                    {
                        "phase": phase,
                        "ns": stamp,
                        "actual": x,
                        "expected": y,
                        "commands": [
                            r + [t["prior_amps"][r[0] // dt, phase]]
                            for r in commands
                            if r[1] == phase and abs(r[0] - stamp) < 4000
                        ],
                        "nearby": [
                            [r for r in seq if abs(r[0] - stamp) < 4000]
                            for seq in (observed, ideal)
                        ],
                    }
                )
                break
    return {
        "counts": [len(observed), len(ideal)],
        "mismatches": events,
        "clamps": sum(r[2] == 0 for r in commands),
        "peak": t["amps"].max(),
    }


def run(session):
    ref = old.compile_bridge(session)
    lib = old.bridge(session)
    stop = end_ns(159)
    with patch.object(refine, "FOLDER", DEST):
        traces = {dt: refine.verified(156, dt) for dt in (100, 50)}
    guide = reference(ref, 50, np.zeros((stop // 50, 4)))
    m = restore(guide, traces, 147)
    with (
        patch.object(old, "CASE", ADVANCE),
        patch.object(control, "CASE", ADVANCE),
        patch.object(control, "recorded", reference),
        patch.object(old, "cell", cached),
        patch.object(local, "cell", cached),
    ):
        for j in range(150, 160, 3):
            start = end_ns(j - 3)
            prefix = {
                k: traces[50][k][: start // 50] for k in ("amps", "ns", "flux", "gates")
            }
            m = old.build(
                (None, None),
                DEST / str(end_ns(j)),
                m,
                prefix,
                guide,
                end_ns(j),
                lambda: None,
            )
        for dt, prefix in traces.items():
            try:
                t, summary = old.replay(m, dt, lib, ref, prefix, stop)
            except ValueError as err:
                tb = err.__traceback__
                while tb and tb.tb_frame.f_code != old.replay.__code__:
                    tb = tb.tb_next
                if not tb or "summary" not in tb.tb_frame.f_locals:
                    raise
                scope = tb.tb_frame.f_locals
                t, summary = scope["trace"], scope["summary"]
            report = dict(checks=summary["checks"], **differences(t, dt))
            persist(session / f"events-{dt}.json", report)
            print(dt, report, flush=True)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "inspect-events"
        and d["through_pitch"] == 159
        and d["additional_s"] <= 600
        and digest(trial.registration()) == digest(read(trial.HERE / "plan.json")),
        "scope",
    )
    guarded(f"events-{len(d['receipts']):02}", d["additional_s"], run)
