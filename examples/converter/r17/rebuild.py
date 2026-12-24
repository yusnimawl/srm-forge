"""Recompute the two angular spacing comparisons from the same held-out fields."""

import csv

import numpy as np

from ..r5.field import score
from ..r9.pilot import decision
from .run import BASE, HERE, PLAN, digest, generate, read, require, sha

DEST = BASE / "m01-r17"


def rows():
    receipt = read(DEST / "receipt.json")
    require(receipt["plan"] == sha(HERE / "plan.json"), "registration")
    for q, p, l in zip(
        PLAN["states"], generate()["states"], read(DEST / "ledger.json"), strict=True
    ):
        label = q["label"]
        f = DEST / (label + ".json")
        cf = DEST / (label + "-check.json")
        require(
            digest(q) == l["id"] and sha(f) == l["raw"] and sha(cf) == l["comparison"],
            "identity",
        )
        raw = read(f)
        original = score({**PLAN, "mesh": raw["mesh"]["size"]}, q, raw, raw["mesh"])
        require(original["verdict"] == l["model"], "verdict")
        for key, width in (("prediction", 2), ("wide", 5)):
            for name in ("joule", "psi", "h", "nm"):
                np.testing.assert_allclose(q[key][name], p[key][name], atol=1e-12)
            result = decision(q[key], q, original["physical"], label)
            c = result["checks"]
            yield {
                "label": label,
                "spacing_ticks": width,
                "tick": q["tick"],
                "equivalent_us": q["equivalent_us"],
                **dict(zip("ABCD", q["amps"], strict=True)),
                "max_mwb": 1000 * c["flux_wb_turn"],
                "error_w": c["torque_equivalent_w"],
                "min_uh": c["min_eigen_uh"],
                "symmetry_h": c["symmetry_h"],
                "fe_nm": original["physical"]["nm"],
                "pred_nm": q[key]["nm"],
                "verdict": result["verdict"],
            }


def plot(data):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), layout="constrained", sharey=True)
    for ax, k in zip(axes, "AB", strict=True):
        ax.axhline(1, color="#ad4131", ls="--", label="Limit")
        for width, color, marker in [(2, "#175848", "o"), (5, "#ac6907", "x")]:
            group = sorted(
                (
                    r
                    for r in data
                    if r["label"].startswith(k) and r["spacing_ticks"] == width
                ),
                key=lambda r: r["equivalent_us"],
            )
            ax.plot(
                [r["equivalent_us"] for r in group],
                [r["max_mwb"] for r in group],
                marker=marker,
                color=color,
                label=f"{width} ticks",
                lw=0,
                ms=7,
            )
        ax.set(
            title=f"Phase {k} perturbation",
            xlabel="Flux change at 293 V (equivalent µs)",
            ylim=(0, 3.7),
        )
        ax.grid(alpha=0.18)
    axes[0].set_ylabel("Largest linkage error (mWb·turn)")
    axes[1].legend()
    fig.savefig(DEST / "reach.png", dpi=160)


if __name__ == "__main__":
    data = list(rows())
    with (DEST / "reach.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    plot(data)
    for width in [2, 5]:
        a = [r for r in data if r["spacing_ticks"] == width]
        print(
            width,
            [r["label"] for r in a if r["verdict"] != "pass"],
            min(r["min_uh"] for r in a),
            max(r["error_w"] for r in a),
        )
