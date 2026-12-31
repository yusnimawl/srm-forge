"""Freeze worst occupied states independently of the displaced cell checks."""

import itertools
import os
from pathlib import Path

import numpy as np

from .r48.plan import PLAN, digest, persist, read, require, sha
from .r48.refine import STEP, coordinate
from .r57.run import FOLDER, end_ns, guarded, old


def select(t, begin, end):
    start, stop = np.searchsorted(t["ns"], [begin, end], side="right")
    candidates = {}

    def mark(index, name):
        candidates.setdefault(start + index, []).append(name)

    amps = t["amps"][start:stop]
    gates = t["gates"][start:stop]
    for k, p in enumerate("ABCD"):
        for name, mask in (
            ("excited", gates[:, k] == 3),
            ("return", gates[:, k] == 0),
            ("freewheel", gates[:, k] == 1),
        ):
            if np.any(mask & (amps[:, k] > 0)):
                mark(np.argmax(amps[:, k] * mask), p + " " + name)
    for key in ["distance_a", "nm", "stored_j"]:
        v = t[key][start:stop]
        mark(v.argmax(), "max " + key)
        if key == "nm":
            mark(v.argmin(), "min torque")
    mark(t["min_pivot"][start:stop].argmin(), "minimum pivot")
    mark(
        np.argmax(np.max(amps, axis=1) - np.max(t["prior_amps"][start:stop], axis=1)),
        "fastest peak rise",
    )
    return candidates


def freeze(through, boundaries):
    cases = []
    stop = end_ns(through)
    for dt in (100, 50):
        f = FOLDER / str(stop) / f"trace-{dt}.npz"
        meta = read(f.parent / f"{stop}-{dt}.json")
        require(
            sha(f) == meta["trace"]
            and digest(meta) == read(f.parent / "completed.json")[str(dt)],
            "trace",
        )
        with np.load(f) as z:
            t = {
                k: z[k]
                for k in (
                    "ns",
                    "amps",
                    "prior_amps",
                    "gates",
                    "flux",
                    "matrix",
                    "nm",
                    "stored_j",
                    "min_pivot",
                    "distance_a",
                )
            }
        for block, (a, b) in enumerate(itertools.pairwise(boundaries)):
            for j, names in sorted(select(t, a, b).items()):
                ns = int(t["ns"][j])
                tick = coordinate(ns) / STEP
                theta = (tick * STEP) % (2 * np.pi)
                label = f"e{len(cases):03}"
                i = t["amps"][j]
                q = {"label": label, "tick": tick, "theta": theta, "amps": i.tolist()}
                p = {
                    **q,
                    "psi": t["flux"][j],
                    "nm": t["nm"][j],
                    "h": t["matrix"][j],
                    "joule": i @ t["flux"][j] - t["stored_j"][j],
                }
                cases.append(
                    {
                        **q,
                        "control": None,
                        "prediction": p,
                        "sha256": digest(p),
                        "dt": dt,
                        "ns": ns,
                        "selection": names,
                        "block": block,
                    }
                )
    return cases


def work(session):
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    frozen = Path(d["freeze"])
    require(sha(frozen) == d["sha"] and d["purpose"] == "envelope", "freeze")
    cases = read(frozen)
    require(0 < len(cases) <= PLAN["max_attempts"], "count")

    def check():
        require(
            not (session / "pause").exists() and sha(frozen) == d["sha"],
            "pause or drift",
        )

    failed = old.validate(old.setup(PLAN), session, cases, check)
    persist(session / "failures.json", failed)
    print(len(cases), "comparisons", len(failed), "failed", flush=True)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(d["purpose"] == "envelope" and d["additional_s"] <= 1500, "scope")
    guarded(f"audit-{len(d['receipts']):02}", d["additional_s"], work)
