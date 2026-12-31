"""Compare three approximations on archived four-phase data."""

import csv
from pathlib import Path

import numpy as np

from ..r9.pilot import decision
from ..r15.patch import restore
from ..r15.run import BASE, read, require, sha
from .model import state

HERE = Path(__file__).parent
DEST = BASE / "m01-r16"


def records():
    data = read(BASE / "m01-r2/registration.json")
    for group in ("loaded", "known"):
        for j, r in enumerate(data[group]):
            yield group, r.get("label", str(j)), r
    for k in (10, 13, 15):
        path = BASE / f"m01-r{k}"
        for row in read(path / "ledger.json"):
            label = row["label"]
            f = path / f"{label}.json"
            c = path / f"{label}-check.json"
            require(sha(f) == row["raw"] and sha(c) == row["comparison"], "record")
            raw = read(f)
            yield (
                f"r{k}",
                label,
                {**read(c)["physical"], "amps": raw["requested"], "tick": raw["tick"]},
            )


def results(values):
    m = restore()
    for (group, label, r), row in zip(records(), values, strict=True):
        i = np.array(r["amps"])
        t = r["tick"]
        require([group, label] == row["id"], "order")
        for method in ("linear", "current", "flux"):
            p = (
                m.state(t, i)
                if method == "linear"
                else state(m, t, i, np.array(row["data"]), method)
            )
            result = decision(p, r, r, label)
            c = result["checks"]
            yield {
                "group": group,
                "label": label,
                "method": method,
                "tick": t,
                "peak_a": max(i),
                "max_mwb": c["flux_wb_turn"] * 1e3,
                "error_w": c["torque_equivalent_w"],
                "min_uh": c["min_eigen_uh"],
                "verdict": result["verdict"],
            }


if __name__ == "__main__":
    data = list(results(read(DEST / "coefficients.json")))
    with (DEST / "scores.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    for group in ("loaded", "known", "r10", "r13", "r15"):
        for method in ("linear", "current", "flux"):
            a = [x for x in data if x["group"] == group and x["method"] == method]
            print(
                group,
                method,
                len(a),
                sum(x["verdict"] == "pass" for x in a),
                *[round(max(x[k] for x in a), 3) for k in ("max_mwb", "error_w")],
                round(min(x["min_uh"] for x in a), 2),
            )
