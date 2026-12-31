"""Coupled inversion on each grid. Verify commands independently with the r53 C replay."""

import numpy as np

from ..r14.bridge import currents, step
from ..r31.plan import STEP
from ..r48.plan import PLAN, require
from ..r48.replay import R, coefficients
from ..r48.windows import measure
from ..r53.control import cases

CASE = dict(cases())["compare_clamp"]
STOP = 2425000
COUNT_NS = 60e9 / (CASE.rpm * CASE.counts)


def enabled(ns):
    turns = np.floor(np.asarray(ns) * 1e-9 * CASE.rpm / 60 * CASE.counts) / CASE.counts
    angle = (6 * turns[..., None] - np.arange(4) / 4) % 1 * 60
    return (angle >= CASE.on) & (angle < CASE.off)


def command(on, i, prior):
    hold = (prior == 0) & (i > CASE.limit - 1)
    return np.where(on, (~(hold | (i >= CASE.limit - 1e-10))).astype(float), -1.0)


def recorded(lib, dt, i):
    g = np.empty(i.shape, np.uint8)
    lib(
        len(i),
        dt,
        0,
        np.ascontiguousarray(i),
        CASE.vector(dt),
        np.zeros(12),
        g,
        np.full(i.shape, np.nan),
    )
    return g


def expected(dt, duty, current):
    # Interpolate a threshold crossing only within its bracketing grid step.
    old = np.vstack((-np.ones(4), duty[:-1]))
    edges = []
    for n, k in zip(*np.nonzero(old != duty), strict=True):
        a, b = old[n, k], duty[n, k]
        delay = 600 if b > a else 200
        if min(a, b) < 0:
            t = np.floor(n * dt / COUNT_NS) * COUNT_NS
        else:
            i = current[n - 1, k]
            t = dt * (n - 1 + (CASE.limit - b - i) / (current[n, k] - i))
        require((n - 1) * dt - 1e-5 <= t <= n * dt + 1e-5, "edge bracket")
        if (n * dt + delay) < len(duty) * dt:
            edges.append([float(t + delay), int(k), int([1, 3, 0][int(b)])])
    return sorted(edges)


def replay(m, dt, lib, reference, prefix, stop):
    start = 0 if prefix is None else int(prefix["ns"][-1])
    lib.init(dt * 1e-9, 0)
    duty = -np.ones(4)
    i = flux = np.zeros(4)
    torque = stored = 0.0
    if prefix is not None:
        i, flux, torque, stored = (
            prefix[k][-1] for k in ("amps", "flux", "nm", "stored_j")
        )
        for n, duty in enumerate(prefix["duty"]):
            g, _ = step(lib, n * dt * 1e-9, duty)
            require(np.array_equal(g, prefix["gates"][n]), "clock restore")
    state = m.state(m.x[0] / STEP, i)
    require(
        max(abs(state["psi"] - flux)) < 1e-12
        and abs(state["nm"] - torque) < 1e-8
        and abs(i @ flux - state["joule"] - stored) < 1e-10,
        "join",
    )
    t, H, u, b = coefficients(m, dt, start, stop)
    on = enabled(np.arange(start, stop, dt))
    rows = []
    for j, ns in enumerate(range(start, stop, dt)):
        duty = command(on[j], i, duty)
        gates, v = step(lib, ns * 1e-9, duty)
        M = H[j] + np.eye(4) * (R * dt * 1e-9 / 2)
        target = flux + dt * 1e-9 * (v - R * i / 2) - b[j]
        x, res, active = currents(M, target)
        mask = np.ix_(active, active)
        pivots = np.diag(np.linalg.cholesky(M[mask])) ** 2
        distance = np.linalg.norm(x - u[j])
        require(active.any() or (ns < 600 and not gates.any()), "conduction")
        require(
            max(x) <= PLAN["guard_a"]
            and distance <= PLAN["radius_a"]
            and np.all(pivots > 1e-6),
            f"support {ns + dt} ns, {distance} A",
        )
        s = m.state(t[j] / STEP, x)
        require(np.max(abs(H[j] @ x + b[j] - s["psi"])) < 1e-12, "inversion")
        energy = x @ s["psi"] - s["joule"]
        rows.append(
            {
                "ns": ns + dt,
                "prior_amps": i,
                "amps": x,
                "prior_flux": flux,
                "flux": s["psi"],
                "prior_nm": torque,
                "nm": s["nm"],
                "prior_stored_j": stored,
                "stored_j": energy,
                "voltage": v,
                "gates": gates,
                "duty": duty,
                "distance_a": distance,
                "matrix": H[j],
                "target": target,
                "residual": res,
                "min_pivot": pivots.min(initial=1.0),
            }
        )
        i, flux, torque, stored = x, s["psi"], s["nm"], energy
    trace = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    if prefix is not None:
        trace = {k: np.concatenate([prefix[k], v]) for k, v in trace.items()}
    trace["prior_gates"] = np.zeros(4)
    require(
        np.array_equal(recorded(reference, dt, trace["prior_amps"]), trace["gates"]),
        "r53 mismatch",
    )
    trace["expected"] = np.array(expected(dt, trace["duty"], trace["prior_amps"]))
    summary = measure([trace], start, stop)
    require(all(summary["checks"].values()), str(summary["checks"]))
    return trace, summary
