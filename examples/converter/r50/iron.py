"""Conditional shaft debit from saved zero-offset nonlinear placement fields only."""

import contextlib
import fcntl
import multiprocessing as mp
import os
import time
from pathlib import Path

import numpy as np

from ..r48.plan import (
    BASE,
    ENDS,
    MANDATE,
    OUT,
    PITCH,
    PLAN,
    ROOT,
    digest,
    persist,
    read,
    require,
    sha,
)
from ..r49.report import result, save

DEST = BASE / "m01-r50"


def curl(points, a):
    """Nodal scalar potential to B in the unrotated lamination frame."""
    u, v = (points[:, j] - points[:, 0] for j in [1, 2])
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    require(np.all(abs(det) > 0), "degenerate")
    return (
        (a[:, 1] - a[:, 0])[:, None] * (-v) + (a[:, 2] - a[:, 0])[:, None] * u
    ) / det[:, None]


def regions(mesh, p):
    from srmapp.losses import CUT_PROCESSES, edge_multiplier, iron_fractions

    laser = CUT_PROCESSES["laser"]
    fractions = iron_fractions(mesh, laser.delta)
    kind = np.array([mesh.region_kind[n] for n in mesh.region_names])
    for i, (part, side, limit) in enumerate(
        [
            (mesh.stator, "stator", p.stator_yoke_inner_radius),
            (mesh.rotor, "rotor", p.rotor_yoke_outer_radius),
        ]
    ):
        tri = part.triangles[kind[part.region_ids] == side + "_iron"]
        points = part.nodes[tri]
        c = points.mean(axis=1)
        yoke = (np.linalg.norm(c, axis=1) > limit) != bool(i)
        area = abs(np.linalg.det(points[:, 1:] - points[:, :1])) / 2
        for label, mask in [("pole", ~yoke), ("yoke", yoke)]:
            partition = np.cumsum(area * mask)
            idx = partition.searchsorted((np.arange(256) + 0.5) * partition[-1] / 256)
            yield {
                "region": side + "_" + label,
                "tri": tri[idx] + (len(mesh.stator.nodes) if i else 0),
                "points": points[idx],
                "centroids": c[idx],
                "area": partition[-1],
                "grade": getattr(p.materials, side),
                "edge": edge_multiplier(fractions[i][idx], laser.a_high, laser.delta),
            }


def placements():
    for i in range(len(ENDS)):
        folder = OUT / f"block-{i:02}"
        active, record, _ = result(folder, 50)
        trace = active / "trace-50.npz"
        require(sha(trace) == record["basis_sha"], "trace")
        with np.load(trace) as raw:
            times = raw["ns"]
            current = raw["amps"]
        files = sorted(
            (folder if i else OUT.parent / "m01-r44").glob("n*.npz"),
            key=lambda f: int(f.stem[1:].split("-")[0]),
        )
        require(len(files) == len(read(folder / "frozen.json")), "placement count")
        for f in files:
            r = read(f.with_suffix(".json"))
            if i:
                require(digest(r["data"]) == r["digest"], "placement hash")
                r = r["data"]
            t = r["end"]
            require(abs(r["theta"] - t * np.pi / (3 * PITCH)) < 1e-10, "angle")
            # Nearest endpoint on the finer accepted trace, comparison only.
            j = np.argmin(abs(times - t))
            require(abs(times[j] - t) <= 50, "placement time")
            yield f, r, np.linalg.norm(current[j] - r["amps"])


def loss(records, fields, times, machine):
    from scipy.interpolate import interp1d

    from srmapp.losses import design_model, load_material, loss_model, waveform_loss

    for i, r in enumerate(records):
        mat = load_material(r["grade"])
        model = design_model(loss_model(r["grade"]), machine.lamination_thickness)
        mass = r["area"] * machine.stack_length * mat.stacking_factor * mat.density
        interp = interp1d(times, fields[:, i], axis=0, bounds_error=True)
        for window in [1, 2]:
            start = (4 + 32 * (window - 1)) * PITCH
            # Reflect at both exact boundaries instead of identifying unlike end fields.
            for samples in (64, 128):
                b = (
                    interp(start + np.linspace(0, 32 * PITCH, 32 * samples + 1))
                    / mat.stacking_factor
                )
                cycle = np.concatenate((b, b[-2:0:-1]))
                el = waveform_loss(cycle, r["centroids"], 64 * PITCH * 1e-9, model)
                watts = mass * el.total
                cut = mass * (r["edge"] - 1) * (el.hysteresis + el.excess)
                yield {
                    "window": window,
                    "samples_per_pitch": samples,
                    "region": r["region"],
                    "material": r["grade"],
                    "mass_kg": mass,
                    "hysteresis_w": mass * el.hysteresis.mean(),
                    "classical_w": mass * el.classical.mean(),
                    "excess_w": mass * el.excess.mean(),
                    "iron_w": watts.mean(),
                    "even_w": watts[::2].mean(),
                    "odd_w": watts[1::2].mean(),
                    "laser_delta_w": cut.mean(),
                    "outside_fit": bool(el.beyond_fit_range),
                    "high_share": el.high_b_share,
                    "low_share": el.low_b_share,
                }


def estimate():
    from srmapp.mechanical import mechanical_loss

    from ..r2.run import build_machine_mesh, inputs

    m, _, model, _, _, _ = inputs()
    actual, p, _, _ = model.design(m["mm"])
    req = model.inputs.requirements
    require(
        m["case_hash"] == PLAN["case"]
        and p == model.ref.machine
        and req.cut_process == "unspecified",
        "machine",
    )
    drag = mechanical_loss(actual, req.bearing, 18961.8).total_w
    mesh = build_machine_mesh(model.ref)
    records = list(regions(mesh, p))
    nodes = np.concatenate([r["tri"] for r in records])
    points = np.concatenate([r["points"] for r in records])
    times, fields, gaps = [], [], []
    for f, r, gap in placements():
        if r["end"] < 4 * PITCH - 11000:
            continue
        require(gap <= PLAN["radius_a"] and sha(f) == r["basis_sha"], "placement")
        with np.load(f) as raw:
            b = curl(points, raw["V"][nodes, 0])
        times.append(r["end"])
        fields.append(b.reshape(4, 256, 2))
        gaps.append(gap)
    times = np.array(times)
    require(
        np.all(np.diff(times) > 0) and np.diff(times).max() <= PLAN["max_step_ns"],
        "time gaps",
    )
    details = {
        "drag_w": drag,
        "placements": len(times),
        "max_dt_ns": np.diff(times).max().item(),
        "max_placement_gap_a": max(gaps).item(),
        "p95_gap_a": np.percentile(gaps, 95).item(),
    }
    print(details, flush=True)
    rows = list(loss(records, np.array(fields), times, p))
    save(DEST / "iron.csv", rows)
    persist(DEST / "sampling.json", details)


def guarded():
    from ..static_batch import resources

    hold = Path(os.environ["HOLD"])
    h = read(hold)
    require(
        h["zero_trial"] == MANDATE
        and not h.get("permit")
        and not h.get("pause")
        and not h["queued"]
        and not h["pending"]
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["cost_s"] + 600 < min(180000, MANDATE["prior_s"] + 45000),
        "hold",
    )
    start = time.monotonic()
    prior = [ROOT / f"runs/m01-r{n}" for n in range(5, 50)]
    with resources(ROOT / "runs/m01-r50") as check, contextlib.ExitStack() as stack:
        for p in prior:
            if (p / "run.lock").exists():
                f = stack.enter_context((p / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        worker = mp.get_context("spawn").Process(target=estimate)
        worker.start()
        try:
            while worker.is_alive():
                check()
                require(
                    read(hold) == h
                    and not any((p / "pause").exists() for p in prior)
                    and time.monotonic() - start < 590,
                    "guard",
                )
                worker.join(0.1)
            require(worker.exitcode == 0, "diagnostic stopped")
        finally:
            if worker.is_alive():
                worker.terminate()
                worker.join()


if __name__ == "__main__":
    guarded()
