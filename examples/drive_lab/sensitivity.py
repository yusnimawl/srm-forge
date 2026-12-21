"""Hold the refined drive currents fixed to separate mesh and quadrature effects."""

import math

import numpy as np

from examples.polarity_iron_loss import loss_summary
from srmapp.drive.coupled import fe_solve
from srmapp.losses import stroke_losses
from srmapp.mechanical import mechanical_loss
from srmapp.turns import turns_scale
from srmcore.mesh import build_machine_mesh


def audit_torque(rpm, coarse_nm, full_nm):
    """Compare two meshes and the two interleaved half-size quadrature rules."""
    coarse_nm, full_nm = np.asarray(coarse_nm), np.asarray(full_nm)
    if (
        coarse_nm.shape != full_nm.shape
        or full_nm.ndim != 1
        or full_nm.size < 4
        or full_nm.size % 2
        or not np.isfinite([coarse_nm, full_nm]).all()
        or not math.isfinite(rpm)
        or rpm <= 0
    ):
        raise ValueError("expected two finite torque traces at the same even sample count")
    factor = rpm * math.pi / 30000
    coarse = float(coarse_nm.mean() * factor)
    full = float(full_nm.mean() * factor)
    halves = [float(full_nm[j::2].mean() * factor) for j in range(2)]
    return {
        "coarse_kw": coarse,
        "full_kw": full,
        "mesh_delta_w": (full - coarse) * 1000,
        "half_grid_kw": halves,
        "half_grid_shift_w": abs(halves[0] - halves[1]) * 500,
    }


def compare(model, coarse, mesh, angles, row, currents, torque, cache, workers):
    """Replay the identical four current traces and calculate loss only for qualified strokes."""
    if row["reason"] is not None:
        raise ValueError("cannot rate an unqualified stroke")
    rpm = row["rpm"]
    mm = model.ref.machine.stack_length * 1000
    actual, m, w, _ = model.design(mm)
    if m != coarse.machine or model.ref.machine != coarse.machine:
        raise ValueError("machines differ across meshes")
    old = build_machine_mesh(coarse)
    positions = angles * old.settings.band_divisions / (2 * math.pi)
    if not np.allclose(positions, np.rint(positions), rtol=0, atol=1e-10):
        raise ValueError("coarse mesh cannot represent the refined angles")
    print("screening mesh replay", rpm, flush=True)
    replay = fe_solve(old, coarse, w, workers=workers, cache_dir=cache, with_l_inc=False)
    sampled = replay(angles, currents, None)
    checks = audit_torque(rpm, sampled.torque, torque)
    if not math.isclose(checks["full_kw"], row["em_kw"], abs_tol=1e-10):
        raise ValueError("different drive result")
    req = model.inputs.requirements
    print("regional iron loss", rpm, flush=True)
    losses = stroke_losses(
        mesh,
        model.ref,
        angles,
        currents * turns_scale(m, w),
        rpm,
        workers=workers,
        cache_dir=cache,
        cut_process=req.cut_process,
    )
    details = loss_summary(losses)
    mech = mechanical_loss(actual, req.bearing, rpm)
    # DC is an input-side expense. Subtract only iron and mechanical drag from converted power.
    details.update(
        mechanical_w=mech.total_w,
        dc_w=float(np.sum(np.mean(currents**2, axis=0)) * w.resistance),
        nominal_shaft_kw=checks["full_kw"] - (losses.iron_w + mech.total_w) / 1000,
    )
    return {"sensitivity": checks, "losses": details, "screening_nm": sampled.torque.tolist()}
