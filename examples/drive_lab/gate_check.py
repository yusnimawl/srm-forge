"""Audit Block A with both dense time grids and one loss budget per settled field point."""

import json
import math

import numpy as np

from examples.polarity_iron_loss import REGIONS
from srmapp.drive.coupled import COUPLING_TOL, FLUX_TOL, winding_map
from srmapp.drive.envelope import _tables
from srmapp.drive.joint import LIMIT, VOLTAGE, ZERO, joint_stroke
from srmapp.drive.ripple import ripple
from srmapp.turns import (
    RIPPLE_HALF_SHARE,
    _lower_inductance,
    _ripple_inductance,
    ripple_volts,
)
from srmcore.maps.identity import design_hash

from .block_a import OMEGA, REQUEST_W, RPM, check_control
from .refine import SAMPLES

TOL_W = 50


def profile(torque, target_nm):
    """Separate mean error and AC torque in Lee et al. (2010), Eq. 26, averaged over uniform samples."""
    t = np.asarray(torque, dtype=float)
    if t.ndim != 1 or t.size < 2 or not np.isfinite(t).all() or not math.isfinite(target_nm) or target_nm <= 0:
        raise ValueError("expected a finite torque trace and positive target")
    return {
        "target_nm": target_nm,
        "mean_nm": float(t.mean()),
        "mean_error_nm": float(t.mean() - target_nm),
        "rms_ac_nm": float(t.std()),
        "normalized_mse": float(np.mean(np.square(t / target_nm - 1))),
    }


def voltages(psi, current, resistance, seconds, end_psi):
    """The explicit flux update uses start current. Also show the endpoint-average reconstruction."""
    emf = np.diff(psi, axis=0, append=end_psi[None, :]) / seconds
    return emf + resistance * current, emf + 0.5 * resistance * (current + np.roll(current, -1, axis=0))


def outcome(powers, valid, target):
    """A single stroke can meet a request even if it overshoots the matching window."""
    if (
        not valid
        or len(powers) != 3
        or not np.isfinite(powers).all()
        or np.ptp(powers) > TOL_W
        or min(powers) < target <= max(powers)
    ):
        return "unresolved"
    if max(powers) < target:
        return "miss"
    return "met"


def in_window(powers, valid, target):
    return outcome(powers, valid, target) == "met" and max(powers) <= target + TOL_W


def matched_pair(first, second, target):
    """Qualify both full estimate ranges before comparing losses at a common output."""
    if not all(in_window(r["shaft_w"], r["valid"], target) for r in (first, second)):
        return False
    return abs(first["shaft_w"][0] - second["shaft_w"][0]) <= TOL_W


def balance(powers, iron, mechanical, dc):
    drag = iron + mechanical
    return {"shaft_w": [w - drag for w in powers], "total_loss_w": dc + drag, "input_w": powers[0] + dc}


def integration(model, field, control, steps):
    _, machine, w, _ = model.design(model.ref.machine.stack_length * 1000)
    check_control(control["on_deg"], control["off_deg"], control["cap_a"], w.current)
    drive = winding_map(model.raw, model.ref, w)
    pitch = 2 * math.pi / machine.n_rotor_poles
    table = _tables(drive, pitch, control["cap_a"], steps + 1)
    return joint_stroke(
        table,
        field["angles"],
        field["psi"],
        field["currents"],
        field["l_inc"],
        rpm=RPM,
        bus_voltage=model.inputs.requirements.bus_voltage_v,
        resistance=w.resistance,
        theta_on=math.radians(control["on_deg"]),
        theta_off=math.radians(control["off_deg"]),
    )


def phase_limits(model, amps, cap):
    _, machine, w, result = model.design(model.ref.machine.stack_length * 1000)
    req = model.inputs.requirements
    peak = float(np.max(np.abs(amps)))
    cur, low = _ripple_inductance(result, machine, w)
    half = (
        RIPPLE_HALF_SHARE
        * ripple_volts(req)
        / (_lower_inductance(cur, low, np.abs(amps)) * req.switching_frequency_hz)
    )
    device = float(np.max(np.abs(amps) + half))
    rms = np.sqrt(np.mean(amps**2, axis=0))
    density = float(rms.max()) / (w.paths * w.copper_area)
    valid = (
        float(amps.min()) >= -1e-7
        and peak <= cap + 1e-7
        and device <= req.phase_current_a
        and density <= model.inputs.j_limit
    )
    return {
        "peak_a": peak,
        "device_a": float(device),
        "rms_a": rms.tolist(),
        "max_j_a_mm2": density / 1e6,
        "current_ok": bool(valid),
        "dc_w": float(np.sum(rms**2) * w.resistance),
    }


def converter(applied, amps, modes, control, bus):
    """Check the signed rail in each phase and the terminal state of each clamped step."""
    steps, phases = amps.shape
    on, off = (round(control[k] * steps / 60) for k in ("on_deg", "off_deg"))
    local = np.arange(steps)[:, None] - np.arange(phases) * steps // phases
    pulse = (local - on) % steps < off - on
    rails = modes == VOLTAGE
    limited = modes == LIMIT
    end = np.roll(amps, -1, axis=0)
    peak = float(np.max(np.abs(applied)))
    error = float(np.max(np.abs(applied[rails] - np.where(pulse[rails], bus, -bus)), initial=0))
    ok = (
        peak <= bus + 1e-5
        and error < 1e-5
        and np.isin(modes, [VOLTAGE, LIMIT, ZERO]).all()
        and pulse[limited].all()
        and np.all(np.abs(end[limited] - control["cap_a"]) < 1e-7)
        and np.all(np.abs(end[modes == ZERO]) < 1e-7)
    )
    return {
        "modes_ok": bool(ok),
        "max_applied_v": peak,
        "max_rail_error_v": error,
        "rail_fraction": float(np.mean(rails)),
        "clamped_fraction": float(np.mean(limited)),
        "rise_fraction": float(np.mean(rails & pulse)),
        "decay_fraction": float(np.mean(rails & ~pulse)),
    }


def dense(model, field, control, steps):
    trace = integration(model, field, control, steps)
    vbus = model.inputs.requirements.bus_voltage_v
    w = model.design(model.ref.machine.stack_length * 1000)[2]
    amps, modes = trace.current, trace.mode
    dt = trace.period / (OMEGA * steps)
    applied, average = voltages(trace.psi, amps, w.resistance, dt, trace.end_psi)
    checks = phase_limits(model, amps, control["cap_a"]) | converter(applied, amps, modes, control, vbus)
    valid = bool(
        trace.valid
        and trace.converged
        and not trace.beyond
        and checks["current_ok"]
        and checks["modes_ok"]
        and np.isfinite(average).all()
        and math.isfinite(trace.torque_loop)
    )
    result = dict(
        **checks,
        periodic=bool(trace.converged),
        closure_v=float(np.max(np.abs(trace.end_psi - trace.psi[0])) / dt),
        beyond=bool(trace.beyond),
        valid=valid,
        loop_w=float(trace.torque_loop * OMEGA),
        max_average_v=float(np.abs(average).max()),
    )
    arrays = {
        "amps": amps,
        "psi": trace.psi,
        "end_psi": trace.end_psi,
        "mode": modes,
        "applied_v": applied,
        "average_v": average,
    }
    return result, arrays


def evaluate(model, folder):
    field = json.loads((folder / "field.json").read_bytes())
    loss = json.loads((folder / "loss.json").read_bytes())
    control = field["control"]
    if (
        field["reference_hash"] != design_hash(model.ref)
        or field["bus_v"] != model.inputs.requirements.bus_voltage_v
    ):
        raise ValueError("different map or voltage")
    with np.load(folder / "field.npz", allow_pickle=False) as source:
        raw = dict(source)
    if (
        field["rpm"] != RPM
        or not 0 < control["target_w"] <= REQUEST_W
        or not 1 <= field["passes"] <= 8
        or not field["settled"]
        or field["strength"] != 1
        or not 0 <= field["change"] < COUPLING_TOL
        or not 0 <= field["residual"] < FLUX_TOL
        or raw["torque"].shape != (SAMPLES,)
        or raw["currents"].shape != (SAMPLES, 4)
        or not np.allclose(raw["angles"], np.arange(SAMPLES) * math.pi / (3 * SAMPLES), rtol=0, atol=1e-12)
        or not all(np.isfinite(v).all() for v in raw.values())
        or not math.isclose(float(raw["torque"].mean() * OMEGA), field["field_w"])
        or set(loss["regions_w"]) != set(REGIONS)
        or not all(math.isfinite(w) and w >= 0 for w in [*loss["regions_w"].values(), loss["mechanical_w"]])
        or not math.isclose(sum(loss["regions_w"].values()), loss["iron_w"])
    ):
        raise ValueError("invalid field or loss record")
    sampled = phase_limits(model, raw["currents"], control["cap_a"])
    t1, first = dense(model, raw, control, 360)
    t2, second = dense(model, raw, control, 720)
    powers = [field["field_w"], t1["loop_w"], t2["loop_w"]]
    accounted = balance(powers, loss["iron_w"], loss["mechanical_w"], t2["dc_w"])
    shaft = accounted["shaft_w"]
    valid = field["settled"] and sampled["current_ok"] and t1["valid"] and t2["valid"]
    # Use the mean loss budget only to set the corresponding EM torque target.
    target_nm = (control["target_w"] + loss["iron_w"] + loss["mechanical_w"]) / OMEGA
    summary = dict(
        **field,
        **loss,
        **accounted,
        sampled=sampled,
        steps_360=t1,
        steps_720=t2,
        ripple=ripple(raw["torque"]),
        torque_nm=raw["torque"].tolist(),
        profile=profile(raw["torque"], target_nm),
        half_grid_shift_w=float(abs(raw["torque"][::2].mean() - raw["torque"].mean()) * OMEGA),
        spread_w=max(shaft) - min(shaft),
        valid=valid,
        gate=outcome(shaft, valid, REQUEST_W),
        target_outcome=outcome(shaft, valid, control["target_w"]),
        within_window=in_window(shaft, valid, control["target_w"]),
    )
    return summary, {f"{key}_{n}": v for n, trace in [(360, first), (720, second)] for key, v in trace.items()}
