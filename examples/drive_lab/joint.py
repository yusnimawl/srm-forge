"""Recheck a control choice with simultaneous four-phase nonlinear field solves."""

import math

import numpy as np

from examples.polarity_iron_loss import rejection
from srmapp.drive.coupled import coupled_stroke
from srmapp.stack import RATED_ALLOWANCE
from srmapp.turns import ripple_half


def joint(model, mm, point, cache, workers, samples=16, passes=8, power_w=30000.0):
    req = model.inputs.requirements
    _, machine, w, result = model.design(mm)
    rpm = point["rpm"]
    omega = rpm * math.pi / 30
    target = power_w / omega

    def attempt(need):
        return coupled_stroke(
            model.raw,
            model.ref,
            w,
            req.bus_voltage_v,
            rpm,
            need,
            machine=machine,
            n_angles=samples,
            workers=workers,
            cache_dir=cache,
            max_passes=passes,
        )

    need = target
    c = attempt(need)
    if c is None:
        need = 0.97 * min(target, point["torque_nm"] / (1 + RATED_ALLOWANCE))
        c = attempt(need)
    reason = rejection(c, rpm, need)
    out = {
        "rpm": rpm,
        "target_nm": target,
        "request_nm": need,
        "full_request": need == target,
        "current_check": "sampled-only" if c is not None else "not-evaluated",
        "reason": reason,
        "accepted": False,
    }
    if c is None:
        return out, c
    peak = float(np.abs(c.currents).max())
    density = float(max(c.i_rms_phases) / (w.copper_area * w.paths))
    peak_switch = peak + ripple_half(result, machine, w, req, peak)[0]
    out.update(
        passes=c.passes,
        strength=c.strength,
        residual=c.flux_residual,
        change=c.last_change,
        on_deg=math.degrees(c.theta_on),
        off_deg=math.degrees(c.theta_off),
        control_a=c.current_limit,
        peak_with_ripple_a=peak_switch,
        j_rms=density / 1e6,
        sampled_peak_a=peak,
        adjusted_nm=c.torque_coupled_nm,
        allowance_nm=c.loss_torque_nm,
        ripple=c.ripple_coupled,
        adjusted_kw=c.torque_coupled_nm * omega / 1000,
        samples=len(c.angles),
    )
    if not reason:
        if not all(
            math.isfinite(v) for v in (density, peak_switch, peak, c.torque_coupled_nm, c.ripple_coupled)
        ):
            reason = "invalid coupled result"
        elif density > model.inputs.j_limit or peak_switch > req.phase_current_a or peak > w.current + 1e-7:
            reason = "current screen"
        elif c.torque_coupled_nm < target:
            reason = "short of target at tested controls"
        elif need < target:
            reason = "reduced request"
    out.update(reason=reason, accepted=reason is None)
    return {
        k: (float(v) if np.isfinite(v) else None) if isinstance(v, (float, np.floating)) else v
        for k, v in out.items()
    }, c
