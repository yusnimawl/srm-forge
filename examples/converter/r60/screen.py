"""Conditional regional loss ledger and fixed-current comparator sensitivity."""

import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from .. import r57_loss
from ..r48.plan import digest, read, require
from ..r49.report import save
from ..r57.offset import check_driver, compile_offsets
from ..r59.refine import verified
from . import run as trial
from .edges import checked, match, transitions
from .run import ADVANCE, DEST, ORIGINAL, end_ns, guarded, old, reference


def screen(dt, t, ref, driver):

    i = t["prior_amps"]
    g = t["gates"]
    require(np.array_equal(g, reference(ref, dt, i)), "C commands")
    offsets = check_driver(driver, dt, t["duty"], g, t["voltage"])
    errors, ties = match(transitions(g, dt, 0), t["expected"].tolist(), dt)
    require(max(errors) <= 100.00001, "timing")
    k = end_ns(156) // dt
    require(
        i[:k].max() < ORIGINAL.limit and not (t["duty"][:k] == 0).any(),
        "clamped prefix",
    )
    guide = reference(ref, dt, np.zeros_like(i))
    require(np.array_equal(guide[:k], g[:k]), "prefix")
    require(np.all((guide == g) | ((guide == 3) & (g == 1))), "chop state")
    # Removing the comparator on the occupied currents gives a voltage opportunity
    # only. Do not integrate those volts through a tangent beyond its validity.
    events = []
    for n, p, v in transitions(t["duty"], dt, -1):
        if v != 0:
            continue
        j = n // dt
        a = j + 200 // dt
        b = a + np.flatnonzero(g[a:, p] != 1)[0]
        require(
            g[a, p] == 1 and g[b, p] == 3 and i[j - 1, p] < ADVANCE.limit <= i[j, p],
            "trip",
        )
        events.append(
            {
                "step_ns": dt,
                "phase": "ABCD"[p],
                "trip_ns": n,
                "freewheel_ns": (b - a) * dt,
                "command_a": i[j, p],
                "peak_a": i[j : b + 1, p].max(),
                "withheld_mwb": 295 * (b - a) * dt * 1e-6,
            }
        )
    require(
        sum(r["freewheel_ns"] for r in events) == np.count_nonzero(guide != g) * dt,
        "chop coverage",
    )
    return events, offsets, ties


def run(session):
    from ..r48.plan import persist
    from ..r59 import refine

    with (
        patch.object(r57_loss, "FOLDER", DEST),
        patch.object(refine, "FOLDER", DEST),
        checked(),
    ):
        r57_loss.run(session)
        ref = old.compile_bridge(session)
        driver = compile_offsets(session)
        events = []
        offsets = []
        ties = {}
        for dt in (100, 50):
            e, o, z = screen(dt, verified(159, dt), ref, driver)
            events.extend(e)
            offsets.extend(o)
            ties[str(dt)] = z
        save(session / "clamps.csv", events)
        save(session / "offsets.csv", offsets)
        persist(session / "ties.json", ties)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "screen-advance"
        and d["through_pitch"] == 159
        and d["additional_s"] <= 300
        and d["loss_pitches"] == 3
        and digest(trial.registration()) == digest(read(trial.HERE / "plan.json")),
        "scope",
    )
    guarded(f"advance-screen-{len(d['receipts']):02}", d["additional_s"], run)
