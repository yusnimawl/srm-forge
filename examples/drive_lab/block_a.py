"""Read the approved bike inputs and screen only 5,304 r/min. Never build a map."""

import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np

from examples.polarity_iron_loss import loss_summary
from srmapp.case import CaseInputs, _fixed, reference_design
from srmapp.drive.coupled import (
    COUPLING_TOL,
    FLUX_TOL,
    UncoupledStroke,
    _phase_currents,
    fe_solve,
    settle_stroke,
    winding_map,
)
from srmapp.drive.envelope import _tables, envelope, fixed_stroke
from srmapp.drive.joint import map_values
from srmapp.losses import stroke_losses
from srmapp.mechanical import mechanical_loss
from srmapp.turns import ripple_half, ripple_volts, turns_scale
from srmcore.maps.dataset import provenance, provenance_hash, read_map
from srmcore.maps.identity import design_hash
from srmcore.materials import library
from srmcore.mesh import build_machine_mesh
from srmcore.solvers.factory import make_solver

from .controls import Model, verify_map
from .refine import common_angles

RPM = 5304
OMEGA = RPM * math.pi / 30
REQUEST_W = 30_000
BUSES = (300, 355)
KEYS = ("section-06", "cut")
ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "1f3959968260716e2ed9bf2a9b0296c164d1dda48a6f62f822bd60a8872d9edb"


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"input differs from approved snapshot: {path.name}")
    return data


def at_bus(case, bus):
    if bus not in BUSES:
        raise ValueError("outside Block A")
    req = case.requirements
    fields = req.model_dump()
    fields.update(bus_voltage_v=bus, base_speed_rpm=RPM, peak_torque_nm=REQUEST_W / OMEGA)
    return case.model_copy(update={"requirements": type(req).model_validate(fields)})


def inputs(plan, maps):
    manifest = json.loads(checked(plan / "manifest.json", MANIFEST))
    checked(plan / "run-list.csv", manifest["run_list_sha256"])
    for file, digest in manifest["source_sha256"].items():
        checked(ROOT / file, digest)
    models = {}
    for key in KEYS:
        spec = manifest["cases"][key]
        case = CaseInputs.model_validate_json(checked(plan / spec["file"], spec["sha256"]))
        ref = reference_design(case)
        for name, digest in spec["full_material_sha256"].items():
            checked(library._data_dir() / (name + ".json"), digest)
        path = maps / ("map_" + spec["map_key"] + ".h5")
        checked(path, spec["map_sha256"])
        raw, saved = read_map(path)
        verify_map(raw, ref, _fixed(case))
        live = provenance(ref, raw.angles, raw.currents, "A", make_solver("ngsolve"))
        if (
            saved != live
            or provenance_hash(live) != spec["map_key"]
            or design_hash(case.design) != spec["physical_design_hash"]
            or design_hash(ref) != spec["reference_design_hash"]
            or raw.filled.any()
        ):
            raise ValueError(f"wrong geometry, map or engine for {key}")
        for bus in BUSES:
            model = Model(at_bus(case, bus), ref, raw)
            _, _, w, _ = model.design(ref.machine.stack_length * 1000)
            if (
                w.current != spec["current_ceiling_a"]
                or not math.isclose(w.resistance, spec["resistance_ohm"])
                or ripple_volts(model.inputs.requirements) != 420
            ):
                raise ValueError("winding or ripple mismatch")
            models[key, bus] = model
    return models


def screen(model, fraction):
    _, m, w, result = model.design(model.ref.machine.stack_length * 1000)
    req = model.inputs.requirements
    cap = w.current * fraction
    drive = winding_map(model.raw, model.ref, w)
    env = envelope(
        drive,
        m,
        req.bus_voltage_v,
        w.resistance,
        [RPM],
        current_limit=cap,
        rms_limit=model.inputs.j_limit * w.copper_area * w.paths,
        n_theta=361,
        n_on=80,
        n_off=80,
    )
    if not math.isfinite(env.power[0]) or env.power[0] <= 0:
        raise ValueError("no periodic map stroke")
    peak = float(np.max(np.abs(env.waveforms.current[0])))
    return {
        "bus_v": req.bus_voltage_v,
        "rpm": RPM,
        "cap_a": cap,
        "fraction": fraction,
        "on_deg": math.degrees(env.theta_on[0]),
        "off_deg": math.degrees(env.theta_off[0]),
        "em_w": float(env.power[0]),
        "torque_nm": float(env.torque[0]),
        "peak_a": peak,
        "device_a": peak + ripple_half(result, m, w, req, peak)[0],
        "rms_a": float(env.i_rms[0]),
        "dc_w": float(env.copper_loss[0]),
        "max_reconstructed_v": float(np.abs(env.waveforms.voltage[0]).max()),
    }


def check_control(on_deg, off_deg, cap_a, ceiling):
    if not (0 <= on_deg < off_deg < on_deg + 60 and 0 < cap_a <= ceiling):
        raise ValueError("control outside the current or angle range")
    if any(abs(round(a * 6) - a * 6) > 1e-8 for a in (on_deg, off_deg)):
        raise ValueError("firing angle differs between time steps")


def qualified(c):
    return (
        not c.unsettled
        and c.strength == 1
        and 0 <= c.last_change < COUPLING_TOL
        and 0 <= c.flux_residual < FLUX_TOL
    )


def seed(model, angles, on_deg, off_deg, cap_a, target_w):
    """The map stroke initializes the fields even if it misses the shaft target."""
    _, m, w, _ = model.design(model.ref.machine.stack_length * 1000)
    check_control(on_deg, off_deg, cap_a, w.current)
    req = model.inputs.requirements
    drive = winding_map(model.raw, model.ref, w)
    first = fixed_stroke(
        drive,
        m,
        req.bus_voltage_v,
        w.resistance,
        RPM,
        math.radians(on_deg),
        math.radians(off_deg),
        cap_a,
        n_theta=361,
    )
    if not first.valid:
        raise ValueError("no periodic map stroke")
    pitch = 2 * math.pi / m.n_rotor_poles
    table = _tables(drive, pitch, cap_a, 361)
    cur = _phase_currents([first.current] * m.n_phases, angles, table.theta, pitch, m.n_phases)
    _, torque = map_values(table, angles, cur)
    return UncoupledStroke(first, table, angles, cur, torque, target_w / OMEGA, 0.0)


def write_record(path, data):
    """Only publish complete, strict JSON into a fresh attempt directory."""
    content = json.dumps(data, allow_nan=False, indent=2) + "\n"
    with path.open("x") as stream:
        stream.write(content)


def run_point(model, output, cache, workers, control, cancel=None):
    actual, m, w, _ = model.design(model.ref.machine.stack_length * 1000)
    req = model.inputs.requirements
    if req.bus_voltage_v not in BUSES or req.base_speed_rpm != RPM or not 0 < control["target_w"] <= REQUEST_W:
        raise ValueError("outside Block A")
    check_control(control["on_deg"], control["off_deg"], control["cap_a"], w.current)
    if any((output / name).exists() for name in ("field.npz", "field.json", "loss.json")):
        raise FileExistsError(output)
    mesh = build_machine_mesh(model.ref)
    angles = common_angles(mesh, m)
    base = seed(model, angles, **control)
    solve = fe_solve(mesh, model.ref, w, workers=workers, cache_dir=cache, cancel=cancel)
    times = []
    final = None

    def capture(a, i, warm):
        nonlocal final
        clock = time.monotonic()
        print("Field pass", len(times) + 1, time.ctime(), flush=True)
        final = solve(a, i, warm)
        times.append(time.monotonic() - clock)
        print("Pass seconds", round(times[-1], 2), flush=True)
        return final

    c = settle_stroke(base, m, req.bus_voltage_v, w.resistance, RPM, base.em_nm, capture, tol=0.001, max_passes=8)
    row = {
        "bus_v": req.bus_voltage_v,
        "rpm": RPM,
        "control": control,
        "reference_hash": design_hash(model.ref),
        "passes": c.passes,
        "pass_seconds": times,
        "strength": c.strength,
        "change": c.last_change,
        "residual": c.flux_residual,
        "settled": qualified(c),
        "field_w": float(final.torque.mean() * OMEGA),
        "map_w": base.first.torque_avg * OMEGA,
    }
    row = {k: None if isinstance(v, float) and not math.isfinite(v) else v for k, v in row.items()}
    print(row, flush=True)
    np.savez(
        output / "field.npz",
        angles=angles,
        currents=c.currents,
        psi=final.psi,
        l_inc=final.l_inc,
        torque=final.torque,
    )
    write_record(output / "field.json", row)
    if not row["settled"]:
        return
    print("Regional losses", time.ctime(), flush=True)
    t = time.monotonic()
    loss = stroke_losses(
        mesh,
        model.ref,
        angles,
        c.currents * turns_scale(m, w),
        RPM,
        workers=workers,
        cache_dir=cache,
        cut_process=req.cut_process,
        cancel=cancel,
        start=final.a,
    )
    summary = loss_summary(loss)
    summary.update(mechanical_w=mechanical_loss(actual, req.bearing, RPM).total_w, seconds=time.monotonic() - t)
    print(summary, flush=True)
    write_record(output / "loss.json", summary)
