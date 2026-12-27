"""Static diagnostics on already opened data. No time integration or guard changes."""

import csv

import numpy as np

from ..r35.local import build
from ..r37.plan import BASE, require
from ..r37.rebuild import rows

PITCH = np.pi / 3
DEST = BASE / "m01-r38"
OMEGA = 18961.8 * np.pi / 30


def transformations():
    """8/6 alternating winding. Build the signed map by rotating both coil groups."""
    slots = np.arange(8)
    winding = np.eye(4)[-slots % 4] * np.array([1, -1, 1, -1, -1, 1, -1, 1])[:, None]
    for direction in (1, -1):
        for r in range(8):
            dest = winding[(direction * slots + r) % 8]
            U = dest.T @ winding / 2
            require(np.array_equal(dest @ U, winding), "coil signs")
            yield direction, r, U


def probe(model, t, i):
    """Unrestricted polynomial for error measurement only, separate from the drive."""
    require(model.x[0] <= t <= model.x[-1], "angle")
    d = i - model.u(t)
    H = model.H(t)
    p = model.p(t) + H @ d
    torque = (
        model.w(t, 1)
        + model.p(t, 1) @ d
        + d @ model.H(t, 1) @ d / 2
        - p @ model.u(t, 1)
    )
    return np.linalg.norm(d), p, torque


def cases(model, field):
    i = np.array(field["amps"])
    p = field["physical"]
    for sign, r, U in transformations():
        a = (sign * field["theta"] + r * np.pi / 4) % PITCH
        for k in range(2):
            t = a + k * PITCH
            if not model.x[0] <= t <= model.x[-1]:
                continue
            dist, flux, nm = probe(model, t, U @ i)
            err = max(abs(U.T @ flux - p["psi"])) * 1000
            dt = abs(sign * nm - p["nm"]) * OMEGA
            yield {
                "ns": field["end"],
                "orientation": sign,
                "rotation": r,
                "theta": t,
                "distance_a": dist,
                "mwb": err,
                "equivalent_w": dt,
                "error_ratio": max(err, dt / 250),
                "inside": dist <= 1.27,
                "pass_screen": err <= 1 and dt <= 250,
            }


def compare():
    model, _ = build()
    for f, _ in rows():
        t = f["theta"] - PITCH
        if not model.x[0] <= t <= model.x[-1]:
            continue
        choices = list(cases(model, f))
        direct = next(
            c
            for c in choices
            if c["orientation"] == 1
            and c["rotation"] == 0
            and abs(c["theta"] - t) < 1e-10
        )
        for method, q in [
            ("direct", direct),
            ("nearest", min(choices, key=lambda r: r["distance_a"])),
            ("oracle", min(choices, key=lambda r: r["error_ratio"])),
        ]:
            yield {"method": method, **q}


def report():
    import matplotlib.pyplot as plt

    records = list(compare())
    with (DEST / "transfer.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=records[0], lineterminator="\n")
        w.writeheader()
        w.writerows(records)
    fig, axes = plt.subplots(2, 1, figsize=(8, 5), sharex=True, layout="constrained")
    for method, color in zip(
        ["direct", "nearest", "oracle"], ["#8e5416", "#25795f", "#905776"], strict=True
    ):
        group = [c for c in records if c["method"] == method]
        d = [r["distance_a"] for r in group]
        print(
            method,
            len(group),
            sum(r["inside"] for r in group),
            sum(r["pass_screen"] for r in group),
            np.median(d),
            max(r["mwb"] for r in group),
            max(r["equivalent_w"] for r in group),
        )
        if method != "oracle":
            for ax, k in zip(axes, ["distance_a", "error_ratio"], strict=True):
                ax.scatter(
                    [r["ns"] / 1e3 for r in group],
                    [r[k] for r in group],
                    s=14,
                    label=method,
                    color=color,
                    alpha=0.8,
                )
    for ax, y, title in zip(
        axes, [1.27, 1], ["Current distance (A)", "Worst error / limit"], strict=True
    ):
        ax.set_ylabel(title)
        ax.axhline(y, color="#9c4125", ls="--")
        ax.set_yscale("log")
        ax.grid(alpha=0.15)
    axes[0].legend(ncol=2)
    axes[0].set_title("Saved fields · transfer from the preceding pitch")
    axes[1].set_xlabel("Time since spinning startup (µs)")
    fig.savefig(DEST / "transfer.png", dpi=150)


if __name__ == "__main__":
    DEST.mkdir(exist_ok=True)
    report()
