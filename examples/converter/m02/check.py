"""M02 verification on absolute time. Solver work uses the same guard as the pilot."""

import os
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

import numpy as np

from .. import r57_loss as regional
from ..r49.report import save
from ..r54_report import compare
from ..r57.offset import check_driver
from ..r58_envelope import select
from ..r60.edges import match, transitions
from . import drive as d
from . import pulse
from .guard import run_guarded
from .plan import (
    CACHE,
    OUT,
    PITCH,
    PLAN,
    RPM,
    WINDOWS,
    bins,
    persist,
    read,
    require,
    sha,
)


def freeze(t, dt, cases):
    for a, b in pairwise((0, 38, *WINDOWS)):
        for j, names in sorted(select(t, a * PITCH, b * PITCH).items()):
            ns = int(t["ns"][j])
            tick = d.refine.coordinate(ns) / d.refine.STEP
            theta = tick * d.refine.STEP % (2 * np.pi)
            i = t["amps"][j]
            q = {
                "label": f"e{len(cases):03}",
                "tick": tick,
                "theta": theta,
                "amps": i.tolist(),
            }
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
                    "sha256": d.digest(p),
                    "dt": dt,
                    "ns": ns,
                    "selection": names,
                    "through": b,
                }
            )


def bridges(t, dt, ref):
    require(
        np.max(t["distance_a"]) <= 1.27
        and t["min_pivot"].min() > 1e-6
        and np.max(t["amps"]) < 150 - 1e-10
        and np.min(t["amps"]) >= 0,
        "support",
    )
    require(
        np.array_equal(pulse.recorded(ref, dt, t["prior_amps"]), t["gates"]),
        "integer counter",
    )
    predicted = pulse.expected(dt, t["duty"], t["prior_amps"])
    require(np.array_equal(predicted, t["expected"]), "edge identity")
    errors, ties = match(transitions(t["gates"], dt, 0), predicted, dt)
    offsets = check_driver(ref[1], dt, t["duty"], t["gates"], t["voltage"])
    return {
        "dt": dt,
        "offsets": offsets,
        "edges": len(errors),
        "ties": len(ties),
        "worst_ns": max(errors),
        "max_support_a": t["distance_a"].max(),
        "min_pivot": t["min_pivot"].min(),
        "peak_a": t["amps"].max(axis=0),
    }


def convergence(w):
    require(len(w) == 2, "windows")
    tests = [x["difference"] for x in w] + [
        compare(w[0][k], w[1][k]) for k in ("coarse", "fine")
    ]
    for x in w:
        for k in ("coarse", "fine"):
            z = x[k]
            require(
                all(z["checks"].values())
                and abs(z["closure_w"]["total"]) <= 5
                and z["gates"]["max_delay_ns"] <= 100.00001
                and abs(
                    z["powers_w"]["converted_torque"] - z["powers_w"]["converted_flux"]
                )
                <= 5,
                "timing or energy",
            )
    require(all(d.prior.within(q) for q in tests), "drift")
    return tests


def audit(session):
    cases = []
    proof = []
    ref = pulse.compile_control(session)
    tr = {}
    for dt in d.STEPS:
        t = d.history(210, dt)
        proof.append(bridges(t, dt, ref))
        freeze(t, dt, cases)
        tr[dt] = t
    persist(session / "freeze.json", cases)
    persist(session / "bridge.json", proof)
    w = []
    for a, b in pairwise(WINDOWS):
        require(bins(a, b) == 20, "carrier bins")
        w.append(d.pair(tr, a * PITCH, b * PITCH))
    warm = d.pair(tr, 78 * PITCH, 90 * PITCH)
    persist(session / "settled.json", {"windows": w, "before": warm})
    tests = convergence(w)
    print(
        len(cases),
        [r["fine"]["powers_w"]["converted_torque"] for r in w],
        tests,
        flush=True,
    )


def occupied(session):
    path = OUT / "freeze.json"
    pinned = sha(path)
    cases = read(path)
    require(
        0 < len(cases) <= PLAN["max_attempts"]
        and {c["through"] for c in cases} == {38, *WINDOWS},
        "case count",
    )

    def check():
        require(sha(path) == pinned and not (session / "pause").exists(), "drift")

    failed = d.old.validate(d.old.setup(PLAN), session, cases, check)
    persist(session / "failures.json", failed)
    print(len(cases), len(failed), flush=True)
    require(not failed, "independent extrema")


def fine(session):
    tr = {dt: d.history(204, dt) for dt in d.STEPS}
    lib = d.old.bridge(session)
    kernel = d.old.compile_kernel(session)
    native = d.old.compile_residual(session)
    ctx = d.old.setup(PLAN)
    ref = pulse.compile_control(session)
    guide = pulse.recorded(ref, 50, np.zeros((d.end(210) // 50, 4)))
    m = d.restore(session, 204, guide, tr)
    with patch.dict(PLAN, max_step_ns=5000):
        for j in range(205, 211):
            folder = CACHE / f"fine-{j:03}"
            m = d.block(
                session, folder, d.end(j), m, tr, ctx, guide, lib, ref, kernel, native
            )
    a, b = 204 * PITCH, 210 * PITCH
    refined = d.pair(tr, a, b)
    proof = [bridges(tr[dt], dt, ref) for dt in d.STEPS]
    del tr
    baseline = d.pair({dt: d.history(210, dt) for dt in d.STEPS}, a, b)
    tests = convergence([baseline, refined])
    persist(
        session / "refinement.json",
        {"refined": refined, "baseline": baseline, "tests": tests, "bridge": proof},
    )
    print(tests, flush=True)


def loss(session):
    from srmapp.mechanical import mechanical_loss

    t = d.history(210, 50)
    times = []
    fields = []
    gaps = []
    for j in range(90, 211, 2):
        folder = d.folder_at(CACHE, j)
        for ns, i, b in regional.sampled(folder, d.end(j - 2), d.end(j)):
            k = round(ns / 50) - 1
            require(abs(t["ns"][k] - ns) <= 25, "registration")
            gaps.append(np.linalg.norm(t["amps"][k] - i))
            times.append(ns)
            fields.append(np.asarray(b))
    del t
    require(max(gaps) <= 1.27 and max(np.diff(times)) <= 10000, "loss support")
    m, _, model, _, _, _ = regional.inputs()
    actual, p, _, _ = model.design(m["mm"])
    require(
        m["case_hash"] == PLAN["case"]
        and p == model.ref.machine
        and model.inputs.requirements.cut_process == "unspecified",
        "case",
    )
    drag = mechanical_loss(actual, model.inputs.requirements.bearing, RPM).total_w
    require(abs(drag - read(OUT / "reference.json")["drag_w"]) < 1e-8, "drag")
    records = list(regional.regions(d.old.setup(PLAN)[0], p))
    b = np.array(fields)
    del fields
    persist(
        session / "coverage.json",
        {
            "max_gap_a": max(gaps),
            "p95_gap_a": np.percentile(gaps, 95),
            "samples": len(b),
            "max_step_ns": int(max(np.diff(times))),
        },
    )
    detail = []
    ledger = []
    with patch.object(regional, "PITCH", PITCH):
        for (lo, hi), w in zip(
            pairwise(WINDOWS), read(OUT / "settled.json")["windows"], strict=True
        ):
            parts = list(
                regional.losses(records, b, np.array(times), p, lo * PITCH, hi * PITCH)
            )
            detail.extend({"through": hi, **q} for q in parts)
            for rate in [64, 128]:
                rows = [q for q in parts if q["samples"] == rate]
                require(len(rows) == 4, "regions")
                iron = sum(q["iron_w"] for q in rows)
                cut = sum(q["laser_w"] for q in rows)
                for dt, k in [(100, "coarse"), (50, "fine")]:
                    c = w[k]["powers_w"]["converted_torque"]
                    ledger.append(
                        {
                            "through": hi,
                            "step": dt,
                            "samples": rate,
                            "converted_w": c,
                            "iron_w": iron,
                            "laser_w": cut,
                            "drag_w": drag,
                            "adjusted_w": c - iron - cut - drag,
                            "outside_fit": any(q["outside_fit"] for q in rows),
                        }
                    )
    save(session / "ledger.csv", ledger)
    save(session / "iron.csv", detail)
    print(ledger[-1], flush=True)
    require(np.ptp([q["adjusted_w"] for q in ledger]) <= 50, "adjusted drift")


TASKS = {"audit": audit, "occupied": occupied, "fine": fine, "loss": loss}


def work(session, task):
    d.verify()
    with d.speed(), pulse.active():
        TASKS[task](session)


if __name__ == "__main__":
    h = read(Path(os.environ["M02_HOLD"]))
    (task,) = h["args"]
    require(h["label"].startswith("check-") and task in TASKS, "scope")
    run_guarded(h["label"], h["budget"], work, task)
