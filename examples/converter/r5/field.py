"""Point adapter. Leave the solver and stroke collector untouched."""

import hashlib

import numpy as np

from ..r4.checks import compare, require
from .plan import SCALE, UNITS5


def geometry(mesh, theta):
    from srmcore.mesh.machine import _signed_areas, mesh_at_angle, triangle_quality

    x = mesh_at_angle(mesh, theta)
    b = x.triangles[x.band_rows]
    areas = _signed_areas(x.nodes, b)

    def fingerprint(*arrays):
        h = hashlib.sha256()
        for a in arrays:
            h.update(a.tobytes())
        return h.hexdigest()

    return {
        "theta": x.rotor_angle,
        "size": [mesh.settings.band_divisions, len(x.nodes), len(x.triangles), len(b)],
        "band_min_deg": triangle_quality(x.nodes, b)[0].min(),
        "band_min_m2": areas.min(),
        "band_m2": areas.sum(),
        "band_sha": fingerprint(b),
        "sha": fingerprint(x.nodes, x.triangles, x.region_ids),
    }


def setup(plan):
    from srmapp.drive.coupled import (
        END_IMAGE_FACTOR,
        end_winding_inductance,
        turns_scale,
    )
    from srmcore.solvers.factory import make_solver

    from ..r2.run import build_machine_mesh, inputs
    from .plan import BASE, read

    m, r, model, w, _, _ = inputs()
    machine = model.ref.machine
    require(
        m["case_hash"] == plan["case"]
        and m["motor_hash"] == plan["motor"]
        and r["control"] == read(BASE / "m01/manifest.json")["control"],
        "motor or commands",
    )
    require(
        machine.n_stator_poles == 8
        and machine.n_rotor_poles == 6
        and machine.n_phases == 4
        and w.turns == 59
        and w.paths == 2
        and machine.coil_polarity == "alternating"
        and machine.materials.coil == "aluminium_1350"
        and abs(m["mm"] - machine.stack_length * 1000) < 1e-10
        and abs(m["kg"] - 6.9999) < 1e-10,
        "configuration",
    )
    scale = {
        "k": turns_scale(machine, w),
        "s": 1.0,
        "end_h": end_winding_inductance(machine, image_factor=END_IMAGE_FACTOR),
    }
    require(scale == plan["scale"], "scaling")
    mesh = build_machine_mesh(model.ref)
    return mesh, model.ref, make_solver(plan["solver"])


def point(ctx, q):
    from srmcore.maps.point import solve_point

    mesh, design, solver = ctx
    m = geometry(mesh, q["theta"])
    amps = np.array(q["amps"]) * SCALE["k"]
    r = solve_point(
        mesh,
        design,
        q["theta"],
        dict(zip("ABCD", map(float, amps), strict=True)),
        solver,
        keep_field=True,
        with_l_inc=True,
    )
    return {
        "label": q["label"],
        "tick": q["tick"],
        "theta": r.angle,
        "requested": q["amps"],
        "units": UNITS5,
        "mesh": m,
        "order": "".join(r.circuits),
        "status": r.status.value,
        "load": r.load_fraction,
        "residual": r.field.residual,
        "delta": r.field.delta_a,
        "iterations": r.iterations,
        "fallbacks": r.fallbacks,
        "amps": r.currents,
        "psi": r.psi,
        "h": r.l_inc,
        "nm": r.torque_arkkio,
        "vw": r.torque_virtual_work,
        "energy": r.energy,
        "coenergy": r.coenergy,
    }


def scale(raw, i, k, s, end_h):
    end = 0.5 * k * k * end_h * (i @ i)
    return {
        "psi": s * k * np.array(raw["psi"]) + k * k * end_h * i,
        "h": k * k * (s * np.array(raw["h"]) + end_h * np.eye(4)),
        "nm": s * raw["nm"],
        "vw": s * raw["vw"],
        "energy": s * raw["energy"] + end,
        "coenergy": s * raw["coenergy"] + end,
        "end_j": end,
    }


def score(plan, q, r, mesh):
    require(r["units"] == UNITS5 and r["order"] == "ABCD", "units/order")
    require(
        r["label"] == q["label"]
        and r["tick"] == q["tick"]
        and r["theta"] == q["theta"]
        and r["mesh"] == mesh
        and mesh["theta"] == q["theta"]
        and mesh["size"] == plan["mesh"],
        "state/mesh",
    )
    i = np.array(q["amps"])
    require(
        r["requested"] == q["amps"]
        and np.array_equal(r["amps"], i * plan["scale"]["k"]),
        "currents",
    )
    require(
        r["status"] in ("OK", "OK_WITH_FALLBACK")
        and r["load"] == 1
        and r["h"] is not None
        and 0 <= r["residual"] <= 1e-8
        and 0 <= r["delta"] <= 1e-8,
        "nonconvergence",
    )
    phys = scale(r, i, **plan["scale"])
    residual = []
    for x, amps in ((r, r["amps"]), (phys, i)):
        for key, shape in (
            ("psi", (4,)),
            ("h", (4, 4)),
            ("nm", ()),
            ("vw", ()),
            ("energy", ()),
            ("coenergy", ()),
        ):
            require(
                np.shape(x[key]) == shape and np.isfinite(x[key]).all(),
                "invalid " + key,
            )
        residual.append(x["energy"] + x["coenergy"] - np.dot(x["psi"], amps))
        require(
            abs(residual[-1]) <= plan["identity_j"]
            and min(x["energy"], x["coenergy"]) >= 0,
            "energy identity",
        )
    diff = {}
    if q["control"]:
        for key, tol in plan["control_abs"].items():
            diff[key] = np.max(abs(np.subtract(phys[key], q["control"][key])))
            require(diff[key] <= tol, "control " + key)
    from ..r4.checks import UNITS

    c = compare(
        q,
        {
            **phys,
            "units": UNITS,
            "converged": True,
            **{k: q[k] for k in ("tick", "amps", "label")},
        },
    )
    del c["raw"]
    mask = np.flatnonzero(i > 0)
    for key, x in (("model", q["prediction"]), ("fe", phys)):
        c[key]["active_h"] = np.array(x["h"])[np.ix_(mask, mask)]
    require(
        c["fe"]["min_uh"] > 1
        and c["fe"]["active_uh"] > 1
        and c["fe"]["symmetry_h"] <= 1e-11,
        "invalid FE tangent",
    )
    return {
        **c,
        "physical": phys,
        "identity_j": residual,
        "control_diff": diff,
        "delta_j": q["prediction"]["joule"] - phys["coenergy"],
    }
