"""One bounded all-phase case at a time. The target never clips available power."""

import argparse
import fcntl
import math
import time

import numpy as np

from examples.drive_lab.block_a import (
    UncoupledStroke,
    _phase_currents,
    _tables,
    fe_solve,
    fixed_stroke,
    loss_summary,
    map_values,
    mechanical_loss,
    qualified,
    settle_stroke,
    stroke_losses,
    turns_scale,
    winding_map,
)
from examples.drive_lab.gate_check import (
    balance,
    converter,
    joint_stroke,
    phase_limits,
    voltages,
)
from srmapp.turns import rescale_stack
from srmcore.maps.stroke import stroke_angles

from .models import (
    BUSES,
    OUT,
    Model,
    build_machine_mesh,
    digest,
    load_models,
    monitor,
    read,
    save,
)
from .screen import omega, point, tables


def at_point(base, motor, bus, rpm):
    if bus not in BUSES or not 0 < rpm <= motor["maxrpm"] or rpm >= 20000:
        raise ValueError("invalid point")
    a, m, w, _ = base.design(motor["mm"])
    design = base.inputs.design.model_copy(update={"machine": a})
    req = base.inputs.requirements.model_copy(
        update={
            "base_speed_rpm": rpm,
            "max_speed_rpm": motor["maxrpm"],
            "peak_torque_nm": 30000 / omega(rpm),
            "bus_voltage_v": bus,
        }
    )
    new = base.inputs.model_copy(update={"design": design, "requirements": req})
    if abs(w.current - motor["cap"]) > 1e-7 or abs(w.resistance - motor["resistance"]) > 1e-9:
        raise ValueError("winding differs")
    ref = base.ref.model_copy(update={"machine": m})
    return Model(new, ref, rescale_stack(base.raw, m.stack_length / base.ref.machine.stack_length))


def initial(model, angles, ctrl):
    req = model.inputs.requirements
    _, m, w, _ = model.design(model.ref.machine.stack_length * 1000)
    on, off = map(math.radians, [ctrl["on_deg"], ctrl["off_deg"]])
    cap = ctrl["cap_a"]
    tau = 2 * math.pi / m.n_rotor_poles
    if not (
        0 <= on < off < on + tau
        and 0 < cap <= w.current
        and all(abs(x * 360 / tau - round(x * 360 / tau)) < 1e-7 for x in (on, off))
    ):
        raise ValueError("control outside grid")
    drive = winding_map(model.raw, model.ref, w)
    first = fixed_stroke(
        drive, m, req.bus_voltage_v, w.resistance, req.base_speed_rpm, on, off, cap, n_theta=361
    )
    if not first.valid:
        raise ValueError("nonperiodic initial stroke")
    t = _tables(drive, tau, cap, 361)
    amps = _phase_currents([first.current] * m.n_phases, angles, t.theta, tau, m.n_phases)
    _, torque = map_values(t, angles, amps)
    return UncoupledStroke(first, t, angles, amps, torque, first.torque_avg, 0.0)


def dense(model, raw, control, n):
    req = model.inputs.requirements
    rpm, bus = req.base_speed_rpm, req.bus_voltage_v
    _, m, w, _ = model.design(model.ref.machine.stack_length * 1000)
    pitch = 360 / m.n_rotor_poles
    t = _tables(winding_map(model.raw, model.ref, w), math.radians(pitch), control["cap_a"], n + 1)
    trace = joint_stroke(
        t,
        raw["angles"],
        raw["psi"],
        raw["currents"],
        raw["l_inc"],
        rpm=rpm,
        bus_voltage=bus,
        resistance=w.resistance,
        theta_on=math.radians(control["on_deg"]),
        theta_off=math.radians(control["off_deg"]),
    )
    dt = trace.period / (omega(rpm) * n)
    amps = trace.current
    applied, avg = voltages(trace.psi, amps, w.resistance, dt, trace.end_psi)
    # converter uses a 60 degree pitch. Pass angles in its normalized frame.
    normalized = dict(control, on_deg=control["on_deg"] * 60 / pitch, off_deg=control["off_deg"] * 60 / pitch)
    checks = phase_limits(model, amps, control["cap_a"]) | converter(
        applied, amps, trace.mode, normalized, bus
    )
    valid = bool(
        trace.converged
        and trace.valid
        and not trace.beyond
        and checks["modes_ok"]
        and checks["current_ok"]
        and np.isfinite(avg).all()
    )
    arrays = {
        "amps": amps,
        "applied_v": applied,
        "mode": trace.mode,
        "psi": trace.psi,
        "end_psi": trace.end_psi,
    }
    return dict(
        checks,
        valid=valid,
        periodic=bool(trace.converged),
        beyond=bool(trace.beyond),
        loop_w=float(trace.torque_loop * omega(rpm)),
    ), arrays


def verdict(powers, valid, target=30000):
    if (
        not valid
        or len(powers) != 3
        or not np.isfinite(powers).all()
        or np.ptp(powers) > 50
        or min(powers) <= target < max(powers)
    ):
        return "unresolved"
    return "above" if min(powers) > target else "miss"


def audit(model, folder):
    field = read(folder / "field.json")
    loss = read(folder / "loss.json")
    with np.load(folder / "field.npz", allow_pickle=False) as source:
        raw = dict(source)
    req = model.inputs.requirements
    rpm = req.base_speed_rpm
    count = len(raw["angles"])
    q = model.ref.machine.n_phases
    if (
        field["rpm"] != rpm
        or field["bus"] != req.bus_voltage_v
        or raw["currents"].shape != (count, q)
        or count < 2
        or count != field.get("count", count)
        or raw["torque"].shape != (count,)
        or not np.allclose(
            raw["angles"],
            np.arange(count) * 2 * math.pi / (model.ref.machine.n_rotor_poles * count),
            rtol=0,
            atol=1e-12,
        )
        or field["strength"] != 1
        or not 1 <= field["passes"] <= 8
        or not 0 <= field["change"] < 0.005
        or not 0 <= field["residual"] < 0.01
        or not field["settled"]
    ):
        raise ValueError("wrong field")
    if not all(np.isfinite(a).all() for a in raw.values()) or not math.isclose(
        loss["iron_w"], sum(loss["regions_w"].values())
    ):
        raise ValueError("invalid field/loss")
    field_w = float(raw["torque"].mean() * omega(rpm))
    sampled = phase_limits(model, raw["currents"], field["control"]["cap_a"])
    t1, d1 = dense(model, raw, field["control"], 360)
    t2, d2 = dense(model, raw, field["control"], 720)
    powers = [field_w, t1["loop_w"], t2["loop_w"]]
    bal = balance(powers, loss["iron_w"], loss["mechanical_w"], t2["dc_w"])
    valid = sampled["current_ok"] and t1["valid"] and t2["valid"]
    row = dict(
        field | loss | bal,
        valid=valid,
        field_w=field_w,
        shaft_nm=bal["shaft_w"][0] / omega(rpm),
        sampled=sampled,
        steps360=t1,
        steps720=t2,
        spread_w=float(np.ptp(powers)),
        gate=verdict(bal["shaft_w"], valid),
        stretch=verdict(bal["shaft_w"], valid, 32000),
    )
    np.savez_compressed(
        folder / "dense.tmp.npz",
        **{f"{name}_{n}": v for n, d in [(360, d1), (720, d2)] for name, v in d.items()},
    )
    (folder / "dense.tmp.npz").replace(folder / "dense.npz")
    return row


def solve(motor, bus, rpm, workers, rank=0, fraction=1.0, samples=None):
    if not (1 <= workers <= 7 and 0 < fraction <= 1 and rank >= 0):
        raise ValueError("invalid setup")
    name = motor["id"]
    count = samples or (62 if motor["phases"] == 3 else 52)
    key = digest(["coupled-1", motor, bus, float(rpm), count, rank, float(fraction)])
    folder = OUT / "coupled" / f"{name}-{bus}-{rpm:g}-{key[:10]}"
    folder.mkdir(parents=True, exist_ok=True)
    completed = folder / "result.json"
    if completed.exists():
        try:
            saved = read(completed)
        except ValueError:
            saved = {}
        if saved.get("cache") == key and saved.get("settled") is False and saved.get("gate") == "unresolved":
            return saved
        if saved.get("cache") == key and saved.get("gate") and (folder / "dense.npz").exists():
            with np.load(folder / "dense.npz", allow_pickle=False) as data:
                if all(data[f"amps_{n}"].shape == (n, motor["phases"]) for n in (360, 720)):
                    return saved
    cancel = monitor()
    if cancel():
        raise RuntimeError("paused")
    start = time.monotonic()
    base = load_models()[motor["section"]]
    model = at_point(base, motor, bus, rpm)
    a, m, w, _ = model.design(motor["mm"])
    req = model.inputs.requirements
    cache = OUT / "field-cache"
    path = folder / "request.json"
    if not path.exists():
        grid = tables(base, motor, (360, 80), [fraction * x for x in [1, 0.95, 0.9, 0.8]])
        row = point(base, motor, bus, rpm, grid)
        controls = [r for r in row["controls"] if not r.get("rejected")]
        save(path, {"cache": key, "screen": row, "control": controls[rank]})
    request = read(path)
    if request["cache"] != key:
        raise ValueError("stale request")
    ctrl = request["control"]
    print(folder.name, ctrl, flush=True)
    mesh = None
    warm = None
    if not (folder / "field.json").exists():
        mesh = build_machine_mesh(model.ref)
        angles = stroke_angles(mesh, 2 * math.pi / m.n_rotor_poles, count)
        if len(angles) != count or not np.allclose(
            angles, np.arange(count) * 2 * math.pi / (count * m.n_rotor_poles), rtol=0, atol=1e-12
        ):
            raise ValueError("nonuniform grid")
        seed = initial(model, angles, ctrl)
        step = fe_solve(mesh, model.ref, w, workers=workers, cache_dir=cache, cancel=cancel)
        times = []
        final = None

        def capture(x, i, start):
            nonlocal final
            if cancel():
                raise RuntimeError("paused")
            clock = time.monotonic()
            final = step(x, i, start)
            times.append(time.monotonic() - clock)
            print(
                time.ctime(),
                "pass",
                len(times),
                round(times[-1], 2),
                round(float(final.torque.mean() * omega(rpm))),
                flush=True,
            )
            return final

        c = settle_stroke(seed, m, bus, w.resistance, rpm, seed.em_nm, capture, tol=0.001, max_passes=8)
        warm = final.a
        field = {
            "id": name,
            "bus": bus,
            "rpm": rpm,
            "kg": motor["kg"],
            "control": ctrl,
            "cache": key,
            "count": count,
            "passes": c.passes,
            "strength": c.strength,
            "change": c.last_change,
            "residual": c.flux_residual,
            "settled": bool(qualified(c)),
            "pass_seconds": times,
            "map_w": seed.first.torque_avg * omega(rpm),
            "seconds_field": time.monotonic() - start,
        }
        np.savez(
            folder / "field.npz",
            angles=angles,
            currents=c.currents,
            psi=final.psi,
            l_inc=final.l_inc,
            torque=final.torque,
        )
        save(
            folder / "field.json",
            {k: None if isinstance(v, float) and not math.isfinite(v) else v for k, v in field.items()},
        )
    field = read(folder / "field.json")
    if field["cache"] != key or field["control"] != ctrl:
        raise ValueError("field mismatch")
    if not field["settled"]:
        result = dict(field, valid=False, gate="unresolved", error="coupling did not settle")
    else:
        if not (folder / "loss.json").exists():
            if cancel():
                raise RuntimeError("paused")
            clock = time.monotonic()
            if mesh is None:
                mesh = build_machine_mesh(model.ref)
            with np.load(folder / "field.npz") as data:
                loss = stroke_losses(
                    mesh,
                    model.ref,
                    data["angles"],
                    data["currents"] * turns_scale(m, w),
                    rpm,
                    workers=workers,
                    cache_dir=cache,
                    cut_process=req.cut_process,
                    cancel=cancel,
                    start=warm,
                )
            save(
                folder / "loss.json",
                dict(
                    loss_summary(loss),
                    mechanical_w=mechanical_loss(a, req.bearing, rpm).total_w,
                    seconds_loss=time.monotonic() - clock,
                ),
            )
        result = audit(model, folder)
    save(folder / "result.json", result)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cases", nargs="+", help="id:bus:rpm[:rank[:fraction[:samples]]]")
    p.add_argument("--workers", type=int, default=5)
    args = p.parse_args()
    motors = {m["id"]: m for m in read(OUT / "motors.json") if "id" in m}
    with (OUT / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for text in args.cases:
            name, bus, rpm, *params = text.split(":")
            kwargs = {k: f(v) for k, f, v in zip(["rank", "fraction", "samples"], [int, float, int], params)}
            row = solve(motors[name], int(bus), float(rpm), args.workers, **kwargs)
            print(name, bus, rpm, row["gate"], row.get("shaft_w"), flush=True)


if __name__ == "__main__":
    main()
