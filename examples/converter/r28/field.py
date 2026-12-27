"""Direct nonlinear field placement. No current or torque interpolation."""

from types import SimpleNamespace

import numpy as np

from ..r5.field import geometry, scale
from ..r5.plan import SCALE, require
from ..r9.reduced import Reduced
from ..r26.cholesky import Symmetric
from ..r27.flux import FluxSystem, invert


def post(problem, a, inv):
    from srmcore.physics.energy import field_energies
    from srmcore.post.quantities import (
        arkkio_torque,
        flux_linkage,
        incremental_inductance,
        virtual_work_torque,
    )

    k = SCALE["k"]
    p = problem.with_currents(k * inv["amps"])
    sys = FluxSystem(p, inv["psi"], 0.0)
    b, nu, dnu = sys.material(a)
    X = Symmetric.solve_tangent(sys, a, nu, dnu, sys.F / k)
    sol = SimpleNamespace(a=a, b=b)
    energy, coenergy = field_energies(p, b)
    raw = {
        "psi": flux_linkage(p, sol),
        "h": incremental_inductance(p, X),
        "nm": arkkio_torque(p, sol),
        "vw": virtual_work_torque(p, sol),
        "energy": energy,
        "coenergy": coenergy,
    }
    return scale(raw, inv["amps"], **SCALE), np.column_stack((a, X))


def sample(ctx, q, initial, diag):
    from srmcore.mesh.machine import mesh_at_angle
    from srmcore.physics.build import machine_problem

    mesh, design, _ = ctx
    angle = q["theta"]
    m = geometry(mesh, angle)
    require(
        m["size"] == [1248, 94231, 188247, 2496]
        and m["band_min_deg"] >= 5
        and m["band_min_m2"] > 0,
        "mesh",
    )
    p = machine_problem(mesh_at_angle(mesh, angle), design, dict.fromkeys("ABCD", 0.0))
    require("".join(p.winding.circuits) == "ABCD", "phases")
    a, inv = invert(p, q["target"], q["extra"], initial)
    diag.update(inv)
    state, V = post(p, a, inv)
    H = state["h"]
    mask = np.ix_(inv["active"], inv["active"])
    diag.update(
        mesh=m,
        physical=state,
        conducting=H[mask],
        pivots=np.diag(np.linalg.cholesky(H[mask])) ** 2,
    )
    _, D = Reduced.band(SimpleNamespace(mesh=mesh, depth=p.depth, V=V), angle)
    require(abs(-0.5 * D[0, 0] - state["vw"]) < 1e-5, "band")
    diag["mixed"] = -SCALE["k"] * D[1:, 0]
    return V
