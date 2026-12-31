"""Rebuild the seven reach comparisons from public artifacts."""

import csv

import numpy as np

from ..r5.field import score
from .run import BASE, HERE, PLAN, digest, generate, read, require, sha

DATA = BASE / "m01-r10"


def rows():
    require(
        generate() == PLAN
        and read(DATA / "receipt.json")["plan"] == sha(HERE / "plan.json"),
        "registration",
    )
    for q, l in zip(PLAN["states"], read(DATA / "ledger.json"), strict=True):
        name = q["label"]
        path = DATA / (name + ".json")
        require(
            l["id"] == digest(q)
            and l["raw"] == sha(path)
            and l["comparison"] == sha(DATA / (name + "-check.json")),
            "ledger",
        )
        r = read(path)
        c = score({**PLAN, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])
        require(c["verdict"] == l["model"], "decision drift")
        yield {
            "state": name,
            "tick": q["tick"],
            "verdict": c["verdict"],
            "pred_nm": q["prediction"]["nm"],
            "fe_nm": c["physical"]["nm"],
            "error_w": c["checks"]["torque_equivalent_w"],
            "max_mwb": c["checks"]["flux_wb_turn"] * 1000,
            "delta_j": c["delta_j"],
            "min_uh": c["checks"]["min_eigen_uh"],
            "max_abs_delta_uh": c["max_delta_uh"],
            "symmetry_h": c["checks"]["symmetry_h"],
            "seconds": l["end_s"] - l["start_s"],
        }


def plot(points):
    import matplotlib.pyplot as plt

    group = points[:5]
    group.sort(key=lambda x: x["tick"])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), layout="constrained")
    fig.suptitle(
        "M01-r10    /    Range of the 30-mode model", weight="bold", fontsize=16
    )
    for key, title, col, mark in [
        ("fe_nm", "Full field", "#00755d", "o"),
        ("pred_nm", "Reduced", "#b33339", "x"),
    ]:
        a.plot(
            [x["tick"] for x in group],
            [x[key] for x in group],
            label=title,
            c=col,
            marker=mark,
            ms=7,
        )
    a.set_xlabel("Mechanical tick   ·   same four currents")
    a.set_ylabel("Torque   ·   N·m")
    a.legend(frameon=False)
    names = [r["state"] for r in points]
    pos = np.arange(len(points))
    for key, limit, title, col, mark in [
        ("error_w", 250, "Torque", "#b33339", "x"),
        ("max_mwb", 1, "Linkage", "#00755d", "o"),
    ]:
        b.scatter(
            [r[key] / limit for r in points], pos, label=title, c=col, marker=mark, s=45
        )
    b.axvline(1, ls="--", color="#4a4944")
    b.set(
        yticks=pos,
        yticklabels=names,
        xscale="log",
        xlabel="Absolute error / limit   ·   fails above 1",
    )
    b.set_ylim(6.6, -1.5)
    b.legend(ncol=2, loc="upper left", frameon=False)
    for ax in (a, b):
        ax.grid(alpha=0.16)
        ax.spines[["right", "top"]].set_visible(False)
    fig.savefig(DATA / "reach.png", dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    points = list(rows())
    with (DATA / "reach.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=points[0], lineterminator="\n")
        w.writeheader()
        w.writerows(points)
    plot(points)
