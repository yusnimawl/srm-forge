"""Compare placement residuals at fixed C and D linkage demand."""

import csv

import numpy as np

from ..r5.field import score
from ..r20.path import anchors
from .plan import BASE, HERE, PLAN, digest, read, require, sha

DEST = BASE / "m01-r21"


def rows():
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for q, a, l in zip(
        PLAN["states"], list(anchors())[-2:], read(DEST / "ledger.json"), strict=True
    ):
        f = DEST / (q["label"] + ".json")
        require(
            l["id"] == digest(q)
            and sha(f) == l["raw"]
            and sha(DEST / (q["label"] + "-check.json")) == l["comparison"],
            "record",
        )
        raw = read(f)
        c = score({**PLAN, "mesh": raw["mesh"]["size"]}, q, raw, raw["mesh"])
        require(c["verdict"] == l["model"], "score")
        r = c["physical"]
        target = q["target_cd"]
        residual = np.subtract(target, r["psi"][2:])
        step = np.linalg.solve(np.array(r["h"])[2:, 2:], residual)
        yield {
            "state": q["label"],
            "c_a": q["amps"][2],
            "d_a": q["amps"][3],
            "initial_a": np.linalg.norm(np.subtract(q["amps"], a["amps"])),
            "initial_mwb": 1000 * max(abs(np.subtract(target, a["psi"][2:]))),
            "new_mwb": 1000 * max(abs(residual)),
            "new_a": np.linalg.norm(step),
            "old_model": c["verdict"],
            "old_max_mwb": 1000 * c["checks"]["flux_wb_turn"],
            "old_error_w": c["checks"]["torque_equivalent_w"],
        }


if __name__ == "__main__":
    data = list(rows())
    with (DEST / "placement.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
