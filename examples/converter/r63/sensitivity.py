"""Local converter derivatives and material exposure from the accepted fields only."""

import os
from pathlib import Path

import numpy as np

from ..r48.replay import R
from ..r49.report import save
from ..r57_loss import inputs, regions, sampled
from .check import DEST, FINE, PITCH, PLAN, START, end_ns, guarded, old, read, require


def derivative(t, dt):
    # Independent perturbations on the measured conduction set. No perturbed
    # trajectory is fed to the magnetic model.
    i = t["amps"]
    a = t["prior_amps"]
    g = t["gates"]
    rise = (g == 3) & (t["last"] == 0)
    fall = (g == 0) & (t["last"] == 3)
    require(np.all(rise.sum(axis=0) == 36) and np.all(fall.sum(axis=0) == 36), "edges")
    h = dt * 1e-9
    # Increased total path drop per volt, bus per volt, additional phase
    # resistance per milliohm, and propagation delays per ns.
    volts = np.zeros((*a.shape, 5))
    volts[:, :, 0] = -h
    volts[:, :, 1] = np.where(g == 3, h, -h)
    volts[:, :, 2] = -h * 0.001 * (i + a) / 2
    n, p = np.nonzero(rise)
    require(n.min() > 0, "boundary")
    old_v = (t["flux"][n - 1, p] - t["prior_flux"][n - 1, p]) / h + R * (
        i[n - 1, p] + a[n - 1, p]
    ) / 2
    volts[n, p, 3] = (old_v - 293) * 1e-9
    volts[:, :, 4] = fall * 590e-9
    di = np.zeros_like(volts)
    dp = np.zeros_like(volts)
    zero = np.zeros((4, 5))
    prev = zero
    e = h * R / 2
    for start in range(0, len(i), 8192):
        rows = slice(start, start + 8192)
        on = i[rows] > 0
        H = t["matrix"][rows]
        M = np.where(on[:, :, None] & on[:, None, :], H, 0.0) + np.eye(4) * np.where(
            on[:, :, None], e, 1.0
        )
        inv = np.linalg.inv(M) * on[:, :, None]
        for j in range(len(inv)):
            k = start + j
            di[k] = inv[j] @ (prev + volts[k])
            dp[k] = H[j] @ di[k]
            prev = dp[k] - e * di[k]
    d0 = np.concatenate([zero[None], di[:-1]])
    increments = np.diff(dp, axis=0, prepend=zero[None])
    require(
        abs((increments + e * (di + d0) - volts)[i > 0]).max() < 1e-12
        and not di[i == 0].any(),
        "variational KVL",
    )
    energy = np.einsum("ijk,ij->k", increments, (i + a) / 2) + np.einsum(
        "ijk,ij->k", (di + d0) / 2, t["flux"] - t["prior_flux"]
    )
    return (energy - i[-1] @ dp[-1]) / (len(i) * h), np.linalg.norm(di, axis=1).max(
        axis=0
    )


def exposure():
    from srmapp.losses import load_material

    m, _, model, _, _, _ = inputs()
    _, p, _, _ = model.design(m["mm"])
    mesh = old.setup(PLAN)[0]
    regions_by_index = list(regions(mesh, p))
    rows = []
    for label, source in (
        ("10us", [(DEST / str(end_ns(j)), j - 3, j) for j in (279, 282)]),
        ("5us", [(FINE / str(j), j - 1, j) for j in range(277, 283)]),
    ):
        fields = np.array(
            [b for f, a, c in source for _, _, b in sampled(f, end_ns(a), end_ns(c))]
        )
        for k, r in enumerate(regions_by_index):
            factor = load_material(r["grade"]).stacking_factor
            peak = np.linalg.norm(fields[:, k], axis=2).max(axis=0) / factor
            rows.append(
                {
                    "spacing": label,
                    "region": r["region"],
                    "sites": len(peak),
                    "above_1p3": int((peak > 1.3).sum()),
                    "median_t": np.median(peak),
                    "p95_t": np.percentile(peak, 95),
                    "max_t": peak.max(),
                }
            )
    return rows


def run(session):
    from unittest.mock import patch

    from .check import refine

    save(session / "peaks.csv", exposure())
    rows = []
    for dt in (50, 100):
        with patch.object(refine, "FOLDER", DEST):
            trace = refine.verified(282, dt)
        a, b = np.searchsorted(
            trace["ns"], [START + n * PITCH for n in (246, 282)], side="right"
        )
        t = {
            k: trace[k][a:b].copy()
            for k in ("amps", "prior_amps", "flux", "prior_flux", "matrix", "gates")
        }
        t["last"] = trace["gates"][a - 1 : b - 1].copy()
        del trace
        w, gain = derivative(t, dt)
        for j, variable in enumerate(
            ["path_drop_V", "loaded_bus_V", "phase_mohm", "rise_ns", "fall_ns"]
        ):
            rows.append(
                {
                    "step": dt,
                    "variable": variable,
                    "conversion_w_per_unit": w[j],
                    "peak_delta_norm_a_per_unit": gain[j],
                }
            )
    save(session / "local.csv", rows)
    print(w, gain, flush=True)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(
        d["purpose"] == "risk150"
        and d["through_pitch"] == 135
        and d["additional_s"] <= 480,
        "scope",
    )
    guarded(f"risk150-{len(d['receipts']):02}", d["additional_s"], run)
