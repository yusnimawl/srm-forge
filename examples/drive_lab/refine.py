"""Retune the two shortlisted designs on finer meshes. All execution is opt-in."""

import argparse
import json
import math
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from examples.polarity_iron_loss import rejection
from srmapp.drive.coupled import coupled_on_map, fe_solve, uncoupled_on_map, winding_map
from srmapp.drive.envelope import _tables, capped_map
from srmapp.drive.joint import joint_stroke
from srmapp.stack import RATED_ALLOWANCE
from srmapp.turns import ripple_half
from srmcore.maps.identity import design_hash
from srmcore.maps.stroke import stroke_angles
from srmcore.mesh import build_machine_mesh
from srmcore.model.design import MeshSettings
from srmcore.model.iron import IronLine

from .controls import Model, verify_map
from .maps import field_map, finalists, fixed
from .sensitivity import compare

SAMPLES = 52
N_THETA = 361
SOURCE = Path(__file__).resolve().parents[2] / "docs/validation/drive-lab/results.json"


def frozen_windows(iron):
    """Reconstruct the individually rounded vertices rather than re-rotating one rounded copy."""
    vertices = json.loads(SOURCE.with_name("field-cut-m.json").read_text())

    def loop(pts):
        return tuple(IronLine(start=a, end=b) for a, b in zip(pts, pts[1:] + pts[:1]))

    return iron.model_copy(
        update={k: tuple(loop(pts) for pts in vertices[k]) for k in ("stator_holes", "rotor_holes")}
    )


def designs(key):
    """Pin geometry against the published screening map, including the physical stack."""
    _, shape, mm = next(s for s in finalists() if s[0] == "section-06")
    if key not in ("section-06", "cut"):
        raise ValueError("unknown section")
    inputs, coarse, w = fixed(shape, mm)
    if key == "cut":
        inputs, coarse, w = fixed(shape, mm, frozen_windows(coarse.machine.iron))
    record = json.loads(SOURCE.read_text())["cases"][key]["screen"]
    if design_hash(coarse) != record["design_hash"] or mm != record["stack_mm"]:
        raise ValueError("geometry differs from the recorded section")
    mesh = MeshSettings(preset="full", airgap_circumferential_divisions=1560)
    design = inputs.design.model_copy(update={"mesh": mesh})
    return inputs.model_copy(update={"design": design}), coarse.model_copy(update={"mesh": mesh}), coarse, w


def common_angles(mesh, machine):
    pitch = 2 * math.pi / machine.n_rotor_poles
    a = stroke_angles(mesh, pitch, SAMPLES)
    if len(a) != SAMPLES or not np.allclose(a, np.arange(SAMPLES) * pitch / SAMPLES, atol=1e-12, rtol=0):
        raise ValueError("angular grid cannot be shared exactly")
    return a


def qualify(c, req, rpm, need, peak, density, cap, valid):
    reason = rejection(c, rpm, need)
    if reason:
        return reason
    if not valid or not all(math.isfinite(x) for x in (peak, density, c.torque_coupled_nm)):
        return "invalid periodic stroke"
    if peak > req.phase_current_a + 1e-8 or density > cap:
        return "current limit"
    return None


def trace_limits(trace, result, m, w, req, cap):
    """Check all phases on the drive time grid. Reject clipped tails even for a single pulse."""
    if not trace.valid or trace.beyond or not np.isfinite(trace.current).all():
        return False
    peak = float(np.max(np.abs(trace.current)))
    rms = float(np.sqrt(np.mean(trace.current**2, axis=0)).max())
    device = peak + ripple_half(result, m, w, req, peak)[0]
    return bool(
        peak <= w.current + 1e-7 and device <= req.phase_current_a and rms <= cap * w.paths * w.copper_area
    )


def neighbours(kw_per_nm, controls, check, baseline_kw):
    """Probe a local correction to the controls. Predictions cannot replace a field solve."""
    rows = []
    for on, off in product((-0.5, 0.0, 0.5), repeat=2):
        if not on and not off:
            continue
        other = controls(on, off)
        power = other.torque_loop * kw_per_nm if check(other) else None
        rows.append(
            {
                "on_offset_deg": on,
                "off_offset_deg": off,
                "predicted_change_w": None if power is None else (power - baseline_kw) * 1000,
            }
        )
    return rows


def trial(model, mesh, point, cache, workers, fraction=1.0):
    mm = model.ref.machine.stack_length * 1000
    _, m, w, result = model.design(mm)
    req = model.inputs.requirements
    rpm = point["rpm"]
    factor = rpm * math.pi / 30000
    angles = common_angles(mesh, m)
    drive = winding_map(model.raw, model.ref, w, m)
    # Use the same firing grid as the dense envelope. Back off only for roundoff at the edge.
    bound = point["torque_nm"] / (1 + RATED_ALLOWANCE)
    need = bound * fraction * (1 - 1e-9)
    upper = (math.floor(bound * factor * 4) + 1) / 4
    if (
        uncoupled_on_map(
            drive, m, req.bus_voltage_v, w.resistance, w.current, rpm, upper / factor, angles, n_theta=N_THETA
        )
        is not None
    ):
        raise ValueError("higher request reached, expand the search")
    solve = fe_solve(mesh, model.ref, w, m, workers=workers, cache_dir=cache)
    last = None

    def capture(a, i, start):
        nonlocal last
        print("solving", rpm, fraction, len(a), flush=True)
        last = solve(a, i, start)
        return last

    c = coupled_on_map(
        drive,
        m,
        req.bus_voltage_v,
        w.resistance,
        w.current,
        rpm,
        need,
        capture,
        angles,
        max_passes=8,
        n_theta=N_THETA,
    )
    if c is None:
        raise ValueError("dense envelope and stroke search disagree")
    capped = capped_map(drive, w.current)
    pitch = 2 * math.pi / m.n_rotor_poles
    tables = _tables(capped, pitch, c.current_limit, N_THETA)

    def command(on=0.0, off=0.0, grid=tables):
        return joint_stroke(
            grid,
            angles,
            last.psi,
            c.currents,
            last.l_inc,
            rpm=rpm,
            bus_voltage=req.bus_voltage_v,
            resistance=w.resistance,
            theta_on=c.theta_on + math.radians(on),
            theta_off=c.theta_off + math.radians(off),
        )

    def acceptable(t):
        return trace_limits(t, result, m, w, req, model.inputs.j_limit)

    trace = command()
    peak = max(c.i_peak, float(np.max(np.abs(trace.current))))
    rms = max(c.i_rms, float(np.sqrt(np.mean(trace.current**2, axis=0)).max()))
    density = rms / (w.paths * w.copper_area)
    device = peak + ripple_half(result, m, w, req, peak)[0]
    reason = qualify(
        c,
        req,
        rpm,
        need,
        device,
        density,
        model.inputs.j_limit,
        acceptable(trace) and peak <= w.current + 1e-7,
    )
    em = last.torque.mean() * factor
    row = {
        "rpm": rpm,
        "map_failed_kw": upper,
        "request_kw": need * factor,
        "map_fraction": fraction,
        "em_kw": float(em),
        "fixed_allowance_kw": c.torque_coupled_nm * factor,
        "equivalent_kw": float(em / (1 + RATED_ALLOWANCE)) if not reason else None,
        "loop_kw": trace.torque_loop * factor,
        "peak_a": peak,
        "peak_with_ripple_a": device,
        "j_rms_a_mm2": density / 1e6,
        "current_limit_a": c.current_limit,
        "on_deg": math.degrees(c.theta_on),
        "off_deg": math.degrees(c.theta_off),
        "ripple_em": float(np.ptp(last.torque) / last.torque.mean()),
        "strength": c.strength,
        "passes": c.passes,
        "change": c.last_change,
        "flux_residual": c.flux_residual,
        "reason": reason,
    }
    row["beyond"] = bool(trace.beyond)
    if reason is None:
        # A time-step sensitivity check, holding the FE linearization and firing angles fixed.
        t2 = command(grid=_tables(capped, pitch, c.current_limit, 2 * N_THETA - 1))
        row["double_steps_valid"] = acceptable(t2)
        row["neighbours"] = neighbours(factor, command, acceptable, row["loop_kw"])
        row["double_steps_loop_kw"] = t2.torque_loop * factor if row["double_steps_valid"] else None
        row["double_steps_peak_a"] = float(np.max(np.abs(t2.current))) if row["double_steps_valid"] else None
    # Failed continuation steps can have undefined residuals. Preserve their rejection.
    return (
        {
            k: (float(v) if math.isfinite(v) else None) if isinstance(v, (float, np.floating)) else v
            for k, v in row.items()
        },
        c.currents,
        last.torque,
    )


def model_for(key, cache, workers):
    inputs, ref, coarse, w = designs(key)
    raw = field_map(ref, w, cache, workers)
    verify_map(raw, ref, w)
    if raw.filled.any():
        raise ValueError("interpolated map point")
    return Model(inputs, ref, raw), coarse


def screening_interval(row):
    """Grid requests covered by the same stroke under the fixed allowance, not a global ceiling."""
    if row["reason"] or not row["double_steps_valid"]:
        return None
    # Require both time grids and the integrated field torque to cover an advertised grid point.
    powers = [row["em_kw"], row["loop_kw"], row["double_steps_loop_kw"]]
    if not all(x is not None and math.isfinite(x) and x > 0 for x in powers):
        return None
    step = 0.25
    available = min(powers) / (1 + RATED_ALLOWANCE)
    covered = math.floor(available / step) * step
    return {"covered_kw": covered, "next_kw": covered + step}


def point_check(model, coarse, mesh, point, cache, workers):
    """Descend from the independent-phase maximum only when joint convergence or a limit fails."""
    rejected = []
    for fraction in (1.0, 0.98, 0.95, 0.90):
        row, currents, torque = trial(model, mesh, point, cache, workers, fraction)
        print(row, flush=True)
        interval = screening_interval(row)
        if interval is None:
            rejected.append(row)
            continue
        angles = common_angles(mesh, model.ref.machine)
        audit = compare(model, coarse, mesh, angles, row, currents, torque, cache, workers)
        return {
            "rejected": rejected,
            "selected": row,
            "allowance_grid": interval,
            "phase_currents_a": currents.tolist(),
            "full_nm": torque.tolist(),
            **audit,
        }
    return {"rejected": rejected, "selected": None}


def run(cache, workers):
    cases = {}
    for key in ("section-06", "cut"):
        print(key, flush=True)
        model, coarse = model_for(key, cache, workers)
        mesh = build_machine_mesh(model.ref)
        angles = common_angles(mesh, model.ref.machine)
        screen = model.evaluate(model.ref.machine.stack_length * 1000, fine=True)
        points = [point_check(model, coarse, mesh, p, cache, workers) for p in screen["points"]]
        cases[key] = {"map": screen, "angles_rad": angles.tolist(), "points": points}
    return {"allowance": RATED_ALLOWANCE, "time_steps": N_THETA - 1, "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solve", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True, help="new JSON report")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    out = args.output.absolute()
    cache = args.cache.resolve()
    if out.exists() or out.is_symlink() or cache.is_relative_to(out) or args.workers < 1:
        parser.error("use a new output file, separate cache and positive worker count")
    out.parent.mkdir(parents=True, exist_ok=True)
    report = run(cache, args.workers)
    with TemporaryDirectory(dir=out.parent) as tmp:
        staged = Path(tmp) / "refinement.json"
        staged.write_text(json.dumps(report, allow_nan=False, indent=2) + "\n")
        # Link rather than replace so a concurrent writer cannot lose a finished report.
        out.hardlink_to(staged)


if __name__ == "__main__":
    main()
