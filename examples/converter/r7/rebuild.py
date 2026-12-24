"""Replay spatial comparisons using archived and new nonlinear solves."""

import csv

from ..r5.field import score
from ..r5.plan import BASE, digest, read, require, sha
from .plan import HERE, generate

DEST = BASE / "m01-r7"


def rows():
    p = read(HERE / "plan.json")
    require(
        digest(generate()) == digest(p)
        and read(DEST / "receipt.json")["plan"] == sha(HERE / "plan.json"),
        "plan",
    )
    for q, l in zip(p["states"], read(DEST / "ledger.json"), strict=True):
        name = q["label"]
        path = DEST / (name + ".json")
        require(
            digest(q) == l["id"]
            and sha(path) == l["raw"]
            and sha(DEST / (name + "-check.json")) == l["comparison"],
            name,
        )
        r = read(path)
        c = score({**p, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])
        require(c["verdict"] == l["model"], name)
        yield {
            "label": name,
            "tick": q["tick"],
            "grid": q["grid"],
            "status": c["verdict"],
            "nodes": r["mesh"]["size"][1],
            "seconds": l["end_s"] - l["start_s"],
            "reference_nm": q["prediction"]["nm"],
            "mesh_nm": c["physical"]["nm"],
            "virtual_nm": c["physical"]["vw"],
            "error_w": c["delta_nm"] * 18961.8 * 3.141592653589793 / 30,
            "max_abs_mwb_turn": c["checks"]["flux_wb_turn"] * 1000,
            "max_abs_delta_uh": c["max_delta_uh"],
            "min_eigen_uh": c["checks"]["min_eigen_uh"],
            "symmetry_h": c["checks"]["symmetry_h"],
            "residual": r["residual"],
            "iterations": r["iterations"],
        }


if __name__ == "__main__":
    points = list(rows())
    with (DEST / "spatial.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=points[0], lineterminator="\n")
        w.writeheader()
        w.writerows(points)
