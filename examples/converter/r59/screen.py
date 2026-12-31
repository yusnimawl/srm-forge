"""Local voltage-impulse sensitivities. Never advance an alternate magnetic state."""

import os
from pathlib import Path

import numpy as np

from ..r48.plan import PITCH, read, require
from ..r48.replay import R
from ..r49.report import save
from ..r57.run import START, guarded
from .refine import verified


def gradient(t, a, b, dt):
    # Column 0 injects at rising edges, column 1 just before release.
    # Use the occupied active set. At zero-current onset include the
    # change in applied versus open-circuit voltage on the incoming phase.
    lo, hi = np.searchsorted(t["ns"], [a, b], side="right")
    require(
        0 < lo < hi < len(t["ns"])
        and np.isin(t["gates"][lo - 1 : hi + 1], [0, 3]).all(),
        "unchopped",
    )
    current = t["amps"][lo:hi]
    old = t["prior_amps"][lo:hi]
    psi = t["flux"][lo:hi]
    dpsi = psi - t["prior_flux"][lo:hi]
    H = t["matrix"][lo:hi]
    g = t["gates"]
    rise = (g[lo:hi] == 3) & (g[lo - 1 : hi - 1] == 0)
    fall = (g[lo:hi] == 3) & (g[lo + 1 : hi + 1] == 0)
    require(np.all(rise.sum(axis=0) == fall.sum(axis=0)), "pulse coverage")
    e = dt * 1e-9 * R / 2
    # d(flux + R i dt/2) / d(timing in us).
    inj = np.zeros((hi - lo, 4, 2))
    j, k = np.nonzero(rise)
    prior = lo + j - 1
    v0 = (t["flux"][prior, k] - t["prior_flux"][prior, k]) / (dt * 1e-9) + R * (
        t["amps"][prior, k] + t["prior_amps"][prior, k]
    ) / 2
    inj[j, k, 0] = (293 - v0) * 1e-6
    inj[:, :, 1] = fall * 590e-6
    di = np.zeros_like(inj)
    dp = np.zeros_like(inj)
    init = np.zeros((4, 2))
    prev = init
    for left in range(0, len(current), 10000):
        right = min(left + 10000, len(current))
        mask = current[left:right] > 0
        block = H[left:right]
        M = np.where(mask[:, :, None] & mask[:, None, :], block, 0.0) + np.eye(
            4
        ) * np.where(mask[:, :, None], e, 1.0)
        inverse = np.linalg.inv(M) * mask[:, :, None]
        for j in range(left, right):
            di[j] = inverse[j - left] @ (prev + inj[j])
            dp[j] = H[j] @ di[j]
            prev = dp[j] - e * di[j]
    # Differentiate the independent flux-work integral and remove endpoint energy.
    di0 = np.concatenate((init[None], di[:-1]))
    dp0 = np.concatenate((init[None], dp[:-1]))
    inc = dp - dp0
    active = current > 0
    require(
        abs((inc + e * (di + di0) - inj)[active]).max() < 1e-12
        and not di[~active].any(),
        "linearized KVL",
    )
    rate = 1 / ((hi - lo) * dt * 1e-9)
    work = (
        np.einsum("ijk,ij->k", inc, (old + current) / 2)
        + np.einsum("ijk,ij->k", (di + di0) / 2, dpsi)
    ) * rate
    storage = (current[-1] @ dp[-1]) * rate
    return (
        work - storage,
        storage,
        np.linalg.norm(di, axis=1).max(axis=0),
        rise.sum(axis=0),
    )


def run(session):
    rows = []
    for dt in (50, 100):
        t = verified(147, dt)
        for n in (75, 111):
            out, storage, gain, edges = gradient(
                t, START + n * PITCH, START + (n + 36) * PITCH, dt
            )
            require(np.all(edges == 36), "full pulses")
            for k, desc in enumerate(("earlier_on", "later_off")):
                rows.append(
                    {
                        "dt": dt,
                        "from_pitch": n,
                        "impulse": desc,
                        "converted_w_per_us": out[k],
                        "stored_w_per_us": storage[k],
                        "max_norm_a_per_us": gain[k],
                    }
                )
        del t
    save(session / "gradient.csv", rows)
    print(rows[-2:], flush=True)


if __name__ == "__main__":
    d = read(Path(os.environ["HOLD"]))["campaign57"]
    require(d["purpose"] == "gradient" and d["additional_s"] <= 300, "scope")
    guarded(f"screen-{len(d['receipts']):02}", d["additional_s"], run)
