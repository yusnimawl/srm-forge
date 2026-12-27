"""Compare existing full-mesh controls with symmetric P1 algebra."""

import csv

import numpy as np

from ..r5.field import score
from .plan import BASE, CONTROLS, HERE, PLAN, digest, read, require, sha

DEST = BASE / "m01-r26"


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
        prev = next(x for x in read(original / "ledger.json") if x["label"] == label)
        require(
            raw["mesh"] == r["mesh"] and raw["requested"] == r["requested"], "identity"
        )
        c = score({**PLAN, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])
        a = prev["end_s"] - prev["start_s"]
        b = l["end_s"] - l["start_s"]
        yield {
            "case": label,
            "reference": k,
            "umfpack_s": a,
            "cholmod_s": b,
            "speedup": a / b,
            "old_iterations": raw["iterations"],
            "new_iterations": r["iterations"],
            "residual": r["residual"],
            "verdict": c["verdict"],
            **c["control_diff"],
        }


if __name__ == "__main__":
    data = list(rows())
    with (DEST / "factor.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    for k in ("umfpack_s", "cholmod_s", "speedup"):
        print(k, np.median([r[k] for r in data[1:]]))
    for k in PLAN["control_abs"]:
        print(k, max(r[k] for r in data))
