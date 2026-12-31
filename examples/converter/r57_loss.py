"""Conditional magnetic and mechanical shaft debit using only the sampled placement fields."""

import os
from pathlib import Path

import numpy as np
from scipy.interpolate import interp1d

from .r2.run import inputs
from .r48.plan import PITCH, PLAN, digest, persist, read, require, sha
from .r49.report import save
from .r50.iron import regions
from .r55.run import START, old, pair
from .r57.run import FOLDER, end_ns, guarded


def sampled(block, begin, stop):
    # Trial rows reaching past an accepted comparator split are not part of the trajectory.
    by_start = {}
    for f in block.glob("field-*.json"):
        row = read(f)
        r = row["data"]
        require(
            digest(r) == row["digest"] and f.stem == "field-" + row["id"],
            "field digest",
        )
        by_start.setdefault(r["start"], []).append(r)
    t = begin
    while t < stop:
        require(t in by_start, "coverage")
        r = min(by_start[t], key=lambda x: x["end"])
        require(0 < r["end"] - t <= 10000, "coverage")
        t = r["end"]
        yield t, r["amps"], r["regional_b"]
    require(t == stop, "endpoint")


def losses(regions, b, t, machine, start, end):
    from srmapp.losses import design_model, load_material, loss_model, waveform_loss

    n = round((end - start) / PITCH)
    require(
        abs(n * PITCH - (end - start)) < 1e-5 and t[0] <= start < end <= t[-1],
        "loss interval",
    )
    for i, row in enumerate(regions):
        mat = load_material(row["grade"])
        model = design_model(loss_model(row["grade"]), machine.lamination_thickness)
        mass = row["area"] * machine.stack_length * mat.stacking_factor * mat.density
        interp = interp1d(t, b[:, i], axis=0, bounds_error=True)
        for rate in (64, 128):
            v = interp(np.linspace(start, end, n * rate + 1)) / mat.stacking_factor
            cycle = np.concatenate((v, v[-2:0:-1]))
            el = waveform_loss(cycle, row["centroids"], 2 * (end - start) * 1e-9, model)
            iron = mass * el.total
            laser = mass * (row["edge"] - 1) * (el.hysteresis + el.excess)
            yield {
                "region": row["region"],
                "samples": rate,
                "grade": row["grade"],
                "mass_kg": mass,
                "iron_w": iron.mean(),
                "laser_w": laser.mean(),
                "odd_w": iron[1::2].mean(),
                "even_w": iron[::2].mean(),
                "high_share": el.high_b_share,
                "outside_fit": bool(el.beyond_fit_range),
            }


def verified_trace(end, dt):
    block = FOLDER / str(end)
    f = block / f"trace-{dt}.npz"
    meta = read(block / f"{end}-{dt}.json")
    require(
        digest(meta) == read(block / "completed.json")[str(dt)]
        and sha(f) == meta["trace"]
        and all(meta["summary"]["checks"].values()),
        "trace",
    )
    with np.load(f) as z:
        return {
            k: z[k]
            for k in (
                "prior_gates",
                "gates",
                "voltage",
                "ns",
                "expected",
                "amps",
                "prior_amps",
                "flux",
                "prior_flux",
                "nm",
                "prior_nm",
                "stored_j",
                "prior_stored_j",
            )
        }


def run(session):
    from srmapp.mechanical import mechanical_loss

    d = read(Path(os.environ["HOLD"]))["campaign57"]
    end = d["through_pitch"]
    n = d["loss_pitches"]
    require(3 <= n <= 36 and end - 2 * n > 18, "coverage")
    t_end = end_ns(end)
    tr = {dt: verified_trace(t_end, dt) for dt in (100, 50)}
    b = []
    times = []
    gaps = []
    for j in range(21, end + 1, 3):
        if j < end - 2 * n:
            continue
        for t, i, v in sampled(FOLDER / str(end_ns(j)), end_ns(j - 3), end_ns(j)):
            times.append(t)
            b.append(v)
            k = round(t / 50) - 1
            require(abs(tr[50]["ns"][k] - t) <= 25, "alignment")
            gaps.append(np.linalg.norm(tr[50]["amps"][k] - i))
    require(max(gaps) <= 1.27 and np.max(np.diff(times)) <= 10000, "placement distance")
    m, _, model, _, _, _ = inputs()
    actual, p, _, _ = model.design(m["mm"])
    require(
        m["case_hash"] == PLAN["case"]
        and p == model.ref.machine
        and model.inputs.requirements.cut_process == "unspecified",
        "machine",
    )
    drag = mechanical_loss(actual, model.inputs.requirements.bearing, 18961.8).total_w
    records = list(regions(old.setup(PLAN)[0], p))
    iron = []
    report = []
    b = np.array(b)
    t = np.array(times)
    for j in [end - n, end]:
        left = START + (j - n) * PITCH
        right = START + j * PITCH
        w = pair(tr, left, right)
        parts = list(losses(records, b, t, p, left, right))
        iron.extend({"through": j, **q} for q in parts)
        for rate in [64, 128]:
            rows = [x for x in parts if x["samples"] == rate]
            nominal = sum(r["iron_w"] for r in rows)
            laser = sum(r["laser_w"] for r in rows)
            for step, key in [(50, "fine"), (100, "coarse")]:
                c = w[key]["powers_w"]["converted_torque"]
                report.append(
                    {
                        "through": j,
                        "pitches": n,
                        "step": step,
                        "samples": rate,
                        "converted_w": c,
                        "drag_w": drag,
                        "iron_w": nominal,
                        "laser_w": laser,
                        "shaft_w": c - drag - nominal,
                        "adjusted_w": c - drag - nominal - laser,
                        "outside_fit": any(x["outside_fit"] for x in rows),
                    }
                )
        persist(session / f"pair-{j}.json", w)
    save(session / "ledger.csv", report)
    save(session / "iron.csv", iron)
    persist(
        session / "coverage.json",
        {
            "max_gap_a": max(gaps),
            "p95_gap_a": np.percentile(gaps, 95),
            "samples": len(b),
            "max_step_ns": int(np.diff(t).max()),
        },
    )
    print("Last 50 ns", report[-2], "Max gap", max(gaps), flush=True)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(d["purpose"] == "regional_loss" and d["additional_s"] <= 300, "scope")
    guarded(f"loss-{len(d['receipts']):02}", d["additional_s"], run)
