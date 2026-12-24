"""Saved nodal snapshot reduction. Never call solve_point here."""

import os
import time
from pathlib import Path

import numpy as np

from ..r4.checks import UNITS, compare
from .reduced import Reduced
from .run import (
    BASE,
    OUT,
    PLAN,
    digest,
    git,
    persist,
    read,
    require,
    resources,
    setup,
    sha,
)


def probes():
    for q in PLAN["states"]:
        yield q["label"], q, q["control"]
    for tick in (35.25, 35.75):
        name = f"g1248-{tick}"
        raw = read(BASE / f"m01-r6/{name}.json")
        yield (
            name,
            {"tick": tick, "amps": raw["requested"]},
            read(BASE / f"m01-r6/{name}-check.json")["physical"],
        )
    for name in ("critical", "overlap"):
        r = read(BASE / f"m01-r4/{name}.json")
        yield name, r, r
    r = next(
        x
        for x in read(BASE / "m01-r2/registration.json")["known"]
        if x["label"] == "frozen_neighbor"
    )
    yield r["label"], r, r


def decision(pred, q, r, name):
    d = {"label": name, "tick": q["tick"], "amps": q["amps"]}
    p = {**pred, **d}
    f = {
        **d,
        **{k: r[k] for k in ("psi", "h", "nm")},
        "units": UNITS,
        "converged": True,
    }
    return compare({"prediction": p, "sha256": digest(p)}, f)


def run(check):
    ref = setup(PLAN)
    from ..r5.field import geometry

    labels = []
    log = read(OUT / "ledger.json")
    for q, l in zip(PLAN["states"], log, strict=True):
        name = q["label"]
        raw = OUT / (name + ".json")
        require(
            l["raw"] == sha(raw) and l["status"] == "saved" and l["id"] == digest(q),
            "receipt",
        )
        r = read(raw)
        require(
            sha(OUT / (name + ".npz")) == r["basis_sha"]
            and geometry(ref[0], q["theta"])["sha"] == r["mesh"]["sha"],
            "basis or mesh drift",
        )
        labels.append(name)
    for subset in ([x for x in labels if ".5" in x], labels):
        check()
        model = Reduced(ref, OUT, subset)
        modes = len(model.K)
        results = {}
        zero, _ = model.state(35.5, np.zeros(4))
        require(zero["joule"] == zero["nm"] == 0 and not np.any(zero["psi"]), "zero")
        results["off"] = zero
        for name, q, r in probes():
            check()
            i = np.array(q["amps"])
            start = time.monotonic()
            try:
                p, x = model.state(q["tick"], i)
                seconds = time.monotonic() - start
                c = decision(p, q, r, name)
                results[name] = {"prediction": p, "seconds": seconds, "check": c}
                if name == "g1248-35.25":
                    start = time.monotonic()
                    warm, _ = model.state(
                        q["tick"] + 0.02, i + np.array([0.01, -0.02, 0.01, 0]), x
                    )
                    results["warm"] = {
                        "seconds": time.monotonic() - start,
                        "point": warm,
                    }
            except (ValueError, np.linalg.LinAlgError) as e:
                results[name] = {"failure": str(e)}
            persist(OUT / f"pilot-{modes}.json", results)
        del model


def main():
    start = time.monotonic()
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    dest = OUT / "pilot-status.json"
    require(
        not dest.exists() and read(OUT / "status.json")["stop"] == "completed",
        "prior or incomplete",
    )
    require(
        h["analysis"] == sha(Path(__file__))
        and h["model"] == PLAN["model"]
        and h["cost_s"] + 180 <= 9000
        and read(OUT / "receipt.json")["commit"] == git("rev-parse", "HEAD"),
        "guard",
    )
    with resources(OUT) as guard:

        def check():
            guard()
            require(
                not any((OUT.parent / f"m01-r{j}/pause").exists() for j in (5, 6, 7, 8))
                and read(hold) == h
                and not h.get("pause")
                and time.monotonic() - start < 180,
                "pause or budget",
            )

        state = {"stop": "interrupted"}
        persist(dest, state)
        try:
            check()
            run(check)
            check()
            state["stop"] = "completed"
        except BaseException as e:
            state["stop"] = str(e)
            raise
        finally:
            state["seconds"] = time.monotonic() - start
            persist(dest, state)


if __name__ == "__main__":
    main()
