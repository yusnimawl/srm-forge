"""Compare prescribed linkage solutions to original current-driven fields."""

import csv

import numpy as np

from ..r5.field import score
from .plan import BASE, CONTROLS, HERE, PLAN, digest, read, require, sha

DEST = BASE / "m01-r27"


def rows():
    require(read(DEST / "receipt.json")["plan"] == sha(HERE / "plan.json"), "receipt")
    for name, s in PLAN["inputs"].items():
        require(sha(BASE / name) == s, "reference")
    for q, l, (k, label) in zip(
        PLAN["states"], read(DEST / "ledger.json"), CONTROLS, strict=True
    ):
        f = DEST / (label + ".json")
        require(
            sha(f) == l["raw"]
            and digest(q) == l["id"]
            and sha(DEST / (label + "-check.json")) == l["comparison"],
            "ledger",
        )
        r = read(f)
        original = BASE / f"m01-r{k}"
        raw = read(original / f"{label}.json")
        require(
            raw["mesh"] == r["mesh"] and raw["requested"] == r["requested"], "identity"
        )
        c = score({**PLAN, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])

        inv = r["recovered"]
        i = np.array(inv["amps"])
        psi = np.array(inv["psi"])
        gap = psi + q["extra_h"] * i - q["target"]
        active = i > 0
        di = max(abs(i - q["amps"]))
        dp = max(abs(psi - q["control"]["psi"]))
        require(
            di <= PLAN["inverse_control"]["a"] and dp <= PLAN["inverse_control"]["wb"],
            "recovery",
        )
        require(
            inv["active"] == active.tolist() == (np.array(q["amps"]) > 0).tolist()
            and min(i) >= 0
            and np.all(gap >= -1e-13)
            and np.max(abs(gap[active])) < 1e-12
            and np.max(abs(gap - inv["gap"])) < 1e-13
            and inv["field_residual"] <= 1e-8
            and inv["delta"] <= 1e-8,
            "conduction",
        )
        yield {
            "case": label,
            "reference": k,
            "on": "".join(np.array(list("ABCD"))[active]),
            "error_a": di,
            "error_wb": dp,
            "blocked_min_wb": min(gap[~active], default=""),
            "newton": inv["iterations"],
            "residual": inv["field_residual"],
            "seconds": l["end_s"] - l["start_s"],
            "verdict": c["verdict"],
            **c["control_diff"],
        }


if __name__ == "__main__":
    data = list(rows())
    with (DEST / "inverse.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
