"""Match simultaneous gate edges without imposing phase-index order within a tick."""

from contextlib import contextmanager
from itertools import groupby
from unittest.mock import patch

from ..r48 import windows
from ..r48.plan import require
from ..r55 import run as baseline
from .diagnose import transitions
from .run import control


def match(actual, expected, dt):
    """Only the phases at an identical observed timestamp may permute."""
    ordered = sorted(expected)
    require(len(ordered) == len(actual), "edge count")
    k = 0
    ties = []
    errors = []
    for t, rows in groupby(actual, key=lambda e: e[0]):
        observed = list(rows)
        ideal = ordered[k : k + len(observed)]
        k += len(observed)
        by_phase = {r[1]: r for r in ideal}
        require(
            len(by_phase) == len(ideal)
            and len({r[1] for r in observed}) == len(observed),
            "duplicate phase",
        )
        for _, phase, gate in observed:
            require(phase in by_phase and by_phase[phase][2] == gate, "edge sequence")
            err = t - by_phase[phase][0]
            require(
                -1e-5 <= err <= min(dt, windows.CONFIG["checks"]["timing_ns"]) + 1e-5,
                "edge delay",
            )
            errors.append(err)
        if len(ideal) > 1:
            ties.append({"tick": t, "observed": observed, "ideal": ideal})
    return errors, ties


def measure(traces, start, end):
    (t,) = traces
    report = windows.measure([t], start, end)
    if report["checks"]["gate_sequence"]:
        return report
    dt = report["step_ns"]
    require(
        t["ns"][0] == dt and not t["prior_gates"].any(), "complete history required"
    )
    actual = transitions(t["gates"], dt, 0)
    errors, ties = match(actual, t["expected"].tolist(), dt)
    pairs = [
        (row, e) for row, e in zip(actual, errors, strict=True) if start <= row[0] < end
    ]
    gates = report["gates"]
    require(ties and [r for r, _ in pairs] == gates["effective"], "edge history")
    delays = [e for _, e in pairs]
    gates.update(errors_ns=delays, max_delay_ns=max(delays, default=0.0))
    report["checks"].update(gate_sequence=True, timing=True)
    return report


@contextmanager
def checked():
    with (
        patch.object(control, "measure", measure),
        patch.object(baseline, "measure", measure),
    ):
        yield
