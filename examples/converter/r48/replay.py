"""Restart the controller from its own grid, preserving the absolute carrier clock."""

import numpy as np

from ..r30.run import CFG, RATE, STEP, R, command, currents, require, step
from ..r31.plan import CARRIER
from ..r33.replay import compare
from ..r33.replay import expected as high_duty


def expected(duty, start, prior):
    """Check both effective edges against the uninterrupted triangular carrier."""
    require(
        set(prior) <= {0, 3} and np.all((duty == -1) | ((duty > 0) & (duty <= 1))),
        "gate request",
    )
    edges = []
    skipped = []
    for j, d in enumerate(duty):
        if d < 0:
            if prior[j] == 3:
                edges.append((start + 200, j, 0))
            continue
        # A crest-to-crossing segment must span the restart history plus the
        # worst propagation and sample rounding. Short segments are unsupported.
        first = d * CARRIER / 2
        require(first > 5000 + 600 + 200, "insufficient steady crest")
        if prior[j] == 0:
            edges.append((start + 600, j, 3))
        if d == 1:
            continue
        gap = (1 - d) * CARRIER
        if gap <= 200:
            skipped.append([start, j, gap])
        else:
            edges.extend(
                [(start + first + 200, j, 1), (start + CARRIER - first + 600, j, 3)]
            )
    answer = sorted(edges), skipped
    if np.all((duty < 0) | (duty > 0.75)):
        require(answer == high_duty(duty, start, prior), "historical timing")
    return answer


def prefix(record, ns, lib):
    # At the carrier peak the last 5 us are steady. Reconstruct both delay
    # counters using that history instead of advancing the whole trace again.
    first = record["snapshots"][-1]
    last = record["samples"][-1]
    require(record["ns"] == ns and last["ns"] + CARRIER == first["ns"], "carrier")
    lib.init(ns * 1e-9, 0)
    duty = np.array(last["duty"])
    expected(duty, last["ns"], first["gates"])
    require(
        not any(t >= first["ns"] - 5000 for t, _, _ in record["effective"]),
        "latch history",
    )
    for t in range(first["ns"] - 5000, first["ns"], ns):
        prior, _ = step(lib, t * 1e-9, duty)
        if t >= first["ns"] - 4000:
            require(np.array_equal(first["gates"], prior), "gate restart")
    return first, np.array(last["request"]), np.array(last["integrator"]), prior


def coefficients(m, ns, START, STOP):
    t = np.arange(START + ns, STOP + ns, ns) * 1e-9 * RATE * STEP
    require(t[0] > m.x[0] and t[-1] == m.x[-1], "angle")
    H = m.H(t)
    u = m.u(t)
    b = m.p(t) - np.einsum("ijk,ik->ij", H, u)
    require(
        np.isfinite(b).all()
        and np.max(abs(H - H.transpose(0, 2, 1))) <= 1e-11
        and min(m.bound()) > 1,
        "tangent",
    )
    return t, H, u, b


def pulse(ns, lib, m, plan, check, reject, record, STOP):
    first, duty, z, prior = prefix(record, ns, lib)
    START = first["ns"]
    i = np.array(first["amps"])
    flux = np.array(first["flux"])
    s = m.state(first["theta"] / STEP, i)
    require(
        max(abs(s["psi"] - flux)) < 1e-12
        and abs(first["nm"] - s["nm"]) < 1e-8
        and max(i) <= plan["guard_a"]
        and np.linalg.norm(i - m.u(first["theta"])) <= plan["radius_a"],
        "restart",
    )
    torque = s["nm"]
    initial = i @ flux - s["joule"]
    stored = initial
    dt = ns * 1e-9
    t, H, u, b = coefficients(m, ns, START, STOP)
    rows = []
    samples = []
    incoming = returned = loss = terminal = converted = 0.0
    peak = i.copy()
    square = np.zeros(4)
    events = []
    ideal = []
    skipped = []
    changes = []
    next_duty = duty
    for j, instant in enumerate(range(START, STOP, ns)):
        if instant % 5000 == 0:
            check()
        if (instant - START) % CARRIER == 0:
            if instant > START:
                duty = next_duty
            next_duty, z, adc = command(instant * 1e-9, i, z, CFG)
            samples.append(
                {
                    "ns": instant,
                    "adc": adc,
                    "amps": i,
                    "request": next_duty,
                    "integrator": z,
                    "duty": duty,
                }
            )
            try:
                ex, skip = expected(duty, instant, prior)
            except ValueError:
                reject(
                    {"step_ns": ns, "ns": instant, "duty": duty, "prior_gates": prior}
                )
                raise
            ideal.extend(ex)
            skipped.extend(skip)
        gates, v = step(lib, instant * 1e-9, duty)
        require(
            np.array_equal(
                v, np.where(gates == 3, 293, np.where(gates == 0, -297, -2))
            ),
            "candidate voltage",
        )
        for k in np.flatnonzero(gates != prior):
            events.append((instant, int(k), int(gates[k])))
        prior = gates
        end = instant + ns
        M = H[j] + np.eye(4) * (R * dt / 2)
        target = flux + dt * (v - R * i / 2) - b[j]
        diag = {
            "ns": end,
            "theta": t[j],
            "prior_amps": i,
            "prior_flux": flux,
            "matrix": H[j],
            "target": target,
            "voltage": v,
            "gates": gates,
            "duty": duty,
        }
        try:
            x, res, active = currents(M, target)
            mask = np.ix_(active, active)
            diag.update(
                amps=x,
                flux=H[j] @ x + b[j],
                conducting=H[j][mask],
                residual=res,
                pivots=np.diag(np.linalg.cholesky(M[mask])) ** 2,
                distance_a=np.linalg.norm(x - u[j]),
            )
            require(
                active.any()
                and max(x) <= plan["guard_a"]
                and diag["distance_a"] <= plan["radius_a"]
                and min(diag["pivots"]) > 1e-6,
                "support",
            )
            s = m.state(t[j] / STEP, x)
            require(np.max(abs(diag["flux"] - s["psi"])) < 1e-12, "inversion")
        except (ValueError, np.linalg.LinAlgError):
            reject(diag)
            raise
        for k in np.flatnonzero((i > 0) != active):
            changes.append([end, int(k), bool(active[k])])
        mean = (i + x) / 2
        incoming += dt * 295 * mean[gates == 3].sum()
        returned += dt * 295 * mean[gates == 0].sum()
        loss += dt * 2 * mean.sum()
        terminal += dt * mean @ v
        square += dt * (i * i + i * x + x * x) / 3
        peak = np.maximum(peak, x)
        converted += dt * (torque + s["nm"]) * 18961.8 * np.pi / 60
        diag.update(prior_nm=torque, prior_stored_j=stored)
        stored = x @ s["psi"] - s["joule"]
        diag["stored_j"] = stored
        torque = s["nm"]
        rows.append({**diag, "nm": torque})
        i, flux = x, s["psi"]
    try:
        errors = compare(events, ideal, ns)
    except ValueError:
        reject(
            {"step_ns": ns, "effective": events, "expected": ideal, "skipped": skipped}
        )
        raise
    change = i @ flux - s["joule"] - initial
    duration = (STOP - START) * 1e-9
    cu = square.sum() * R
    balance = (terminal - change - converted - cu) / duration
    require(
        abs(balance) <= 5 and abs(incoming - returned - loss - terminal) < 1e-9,
        "energy",
    )
    far = max(rows, key=lambda r: r["distance_a"])
    keep = {
        far["ns"],
        *[q[0] for q in changes],
        *[
            r["ns"]
            for r in (
                min(rows, key=lambda r: r["nm"]),
                max(rows, key=lambda r: r["nm"]),
            )
        ],
    }
    return {
        "ns": ns,
        "samples": samples,
        "effective": events,
        "expected": ideal,
        "errors_ns": errors,
        "skipped": skipped,
        "changes": changes,
        "incoming_j": incoming,
        "returned_j": returned,
        "device_j": loss,
        "terminal_j": terminal,
        "converted_j": converted,
        "change_j": change,
        "copper_j": cu,
        "peak_a": peak,
        "rms_a": np.sqrt(square / duration),
        "balance_w": balance,
        "max_distance_a": far["distance_a"],
        "furthest_ns": far["ns"],
        "snapshots": [
            {
                k: r[k]
                for k in ("ns", "amps", "flux", "nm", "theta", "distance_a", "gates")
            }
            for r in rows
            if r["ns"] == STOP or r["ns"] % 5000 == 0 or r["ns"] in keep
        ],
    }, rows
