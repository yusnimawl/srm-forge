"""Fixed-winding development comparisons. Reuse only complete, identical maps."""

import os
import time
from dataclasses import asdict

import numpy as np

from srmapp.case import CaseInputs, FixedWinding, _fixed, reference_design
from srmapp.evaluate import cached_raw_map
from srmapp.sizing.estimates import active_mass
from srmapp.turns import turns_scale
from srmcore.maps import build_map
from srmcore.maps.identity import design_hash
from srmcore.model.design import Design
from srmcore.model.validator import require_valid

from ..audit import p, preset
from ..common import BASE, batch, digest, read, require, sha, write
from ..reduce import close, power_balance
from ..registration import DOG, NOMINAL
from .cost import DEST, WORK
from .register import verify_pools


def load_map(ref, imax, cancel):
    clock = time.monotonic()
    local = WORK / "maps"
    for root in (
        local,
        BASE / "cache-bike",
        BASE / "cache-bike-studies",
        BASE / "cache-search",
        BASE / "runs/refine-drive/cache",
        BASE / "runs/drive-lab/cache",
    ):
        raw = cached_raw_map(ref, imax, cache_dir=root)
        if raw is not None:
            break
    hit = raw is not None
    if not hit:
        raw = build_map(ref, imax, cache_dir=local, workers=7, cancel=cancel)
        root = local
    elapsed = time.monotonic() - clock
    restored = cached_raw_map(ref, imax, cache_dir=root)
    require(
        restored is not None
        and restored.complete
        and raw.complete
        and not raw.filled.any()
        and raw.design_hash == design_hash(ref)
        and raw.excited == "A"
        and len(raw.circuits) == ref.machine.n_phases
        and np.allclose(raw.currents[-1], imax)
        and np.array_equal(raw.psi, restored.psi)
        and np.isfinite(raw.psi).all(),
        "map validation",
    )
    return restored, {
        "hit": hit,
        "ref": raw.design_hash,
        "top_a": imax,
        "angles": len(raw.angles),
        "currents": len(raw.currents),
        "build_s": elapsed,
        "validated_s": time.monotonic() - clock,
    }


def development(item, cancel):
    from examples.drive_lab.controls import Model

    req, cfg = preset(295)
    d = Design.model_validate(item["design"])
    require_valid(d)
    m = d.machine
    require(
        digest([item["parent"], digest(m.model_dump(mode="json")), item["winding"]])
        == item["variant"],
        "variant",
    )
    fixed = FixedWinding(turns=m.turns_per_pole, paths=item["winding"]["paths"])
    case = CaseInputs(
        requirements=req,
        design=d,
        winding=fixed,
        j_limit=cfg.j_limit,
        j_peak=cfg.j_peak,
        j_peak_max=cfg.peak_cap,
    )
    w = _fixed(case)
    require(
        w is not None
        and asdict(w) == item["winding"]
        and active_mass(m).total <= 7
        and all(lim.status == "pass" for lim in p.hard_limits(req, m)),
        "mass, winding or mechanical",
    )
    ref = reference_design(case)
    stage = p.stage1(req, ref.machine, cfg.resolved_margin, cfg.j_peak, cfg.peak_cap)
    checked = p.at_stack(
        ref.machine, p.lower_stack(ref.machine, stage, req, cfg.stack_target)
    )
    passed = stage.passes and all(
        l.status == "pass" for l in p.hard_limits(req, checked)
    )
    require(passed, "stack replay")
    raw, stats = load_map(ref, w.current * turns_scale(ref.machine, w), cancel)
    model = Model(case, ref, raw)
    mm = m.stack_length * 1000
    _, _, limited, _ = model.design(mm)
    motor = {
        "id": item["variant"],
        "mm": mm,
        "section": item["family"],
        "kg": active_mass(m).total,
        "parts": asdict(active_mass(m)),
        "cap": limited.current,
        "resistance": w.resistance,
        "rotor": m.n_rotor_poles,
        "maxrpm": req.max_speed_rpm,
        "phases": m.n_phases,
        "design": design_hash(d),
    }
    return model, motor, stats | {"stage1": passed, "lower_m": checked.stack_length}


def screen(model, motor, solver, bus, rpm, grid):
    s = solver.point(model, motor, bus, rpm, grid)
    if not s.get("best"):
        return {"bus": bus, "rpm": rpm, "error": s.get("error", "unsupported")}
    return {
        "bus": bus,
        "rpm": rpm,
        "command": s["best"],
        "em_w": s["em_w"],
        "device_a": s["device"],
        "j": s["j"],
    }


def run(path):
    verify_pools()
    require(
        sha(DEST / "requests.json")
        == "936f7a7807a0e585ba3111ddf790ac83c124f840eda8d176dfba460af39ec339"
        and sha(DEST / "PLAN.md")
        == "0ce1275c0482160a7edd9f7baffe8bbfa2cb94a91e23069c06a2fe385b800971",
        "registration",
    )
    task = read(path / "reservation.json")["experiment"]
    if task.startswith("f"):
        from ..profile import verify

        archive = verify()
    else:
        os.environ["OUT"] = str(WORK)
    from examples.capability import coupled as solver

    from .solve import identify, resume, solve

    cancel = solver.monitor()
    require(not cancel(), "resource")
    if task.startswith("f"):
        from .band import prepare

        model, motor, control, ref, count, stats = prepare(task, archive)
        rpm = NOMINAL
        write(path / "band.json", stats)
    else:
        slot = int(task[1:])
        item = next(
            x
            for x in read(DEST / "requests.json")
            if x["slot"] == slot and x["fallback"] == 0
        )
        rpm = 6630.0 if task[0] == "d" else NOMINAL
        count = item["stations"]
        base, motor, stats = development(item, cancel)
        write(path / "map.json", stats)
        grid = solver.tables(base, motor, (360, 80), [1.0, 0.95, 0.90, 0.80])
        screens = [
            screen(base, motor, solver, b, v, grid)
            for b, v in [
                (295, 6630.0),
                (295, NOMINAL),
                (295, DOG),
                (300, 6630.0),
                (355, 6630.0),
            ]
        ]
        write(path / "screens.json", screens)
        control = next(
            x["command"] for x in screens if x["bus"] == 295 and x["rpm"] == rpm
        )
        model = solver.at_point(base, motor, 295, rpm)
        ref = model.ref
    key = identify(motor, ref, control, count, 295, rpm)
    folder = WORK / key
    folder.mkdir(exist_ok=True)
    identity = {
        "key": key,
        "motor": motor,
        "ref": ref.model_dump(mode="json"),
        "command": control,
        "count": count,
        "rpm": rpm,
        "bus": 295,
    }
    resume(folder, identity)
    angles = np.arange(360) * 2 * np.pi / (360 * motor["rotor"])
    seed = solver.initial(model, angles, control)
    limits = solver.phase_limits(model, seed.currents, control["cap_a"])
    require(limits["current_ok"], "fast current")
    r = solve(folder, model, ref, motor, control, count, key, cancel)
    out = {
        "task": task,
        "key": key,
        "rpm": rpm,
        "control": control,
        "fast": limits,
        "fast_em_w": seed.em_nm * solver.omega(rpm),
        "data": r,
        "work": [],
    }
    if r["settled"]:
        close(r["map_w"], out["fast_em_w"], "map")
        close(r["input_w"], r["total_loss_w"] + r["shaft_w"][0], "balance")
        with np.load(folder / "dense.npz") as dense:
            for n in (360, 720):
                flow = power_balance(
                    dense, n, motor["rotor"] * rpm / 60, motor["resistance"]
                )
                close(flow["closed_w"], r[f"steps{n}"]["loop_w"], "energy")
                close(flow["dc_w"], r[f"steps{n}"]["dc_w"], "copper")
                out["work"].append(flow)
    if task.startswith("f") and r["settled"]:
        close(out["fast_em_w"], stats["map_w"], "phase map shift")
        out["vs_archive_w"] = r["shaft_w"][0] - stats["baseline_w"]
    out["hashes"] = {f.name: sha(f) for f in folder.iterdir() if f.is_file()}
    write(path / "point.json", out)
    print(
        task,
        r["gate"],
        r.get("shaft_w"),
        {k: v for k, v in stats.items() if k != "old_ref"},
        flush=True,
    )


if __name__ == "__main__":
    run(batch())
