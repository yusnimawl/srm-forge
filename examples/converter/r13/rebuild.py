"""Auditable table of the fresh static checks. No simulation."""

import csv

import numpy as np

from ..r5.field import score
from .plan import restore
from .run import BASE, HERE, PLAN, digest, read, require, sha

DEST = BASE / "m01-r13"


def rows():
    model = restore()
    require(sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "plan")
    for q, l in zip(PLAN["states"], read(DEST / "ledger.json"), strict=True):
        path = DEST / (q["label"] + ".json")
        require(
            l["id"] == digest(q)
            and sha(path) == l["raw"]
            and sha(DEST / (q["label"] + "-check.json")) == l["comparison"],
            "ledger",
        )
        r = read(path)
        p = model.state(q["tick"], np.array(q["amps"]))
        for k, v in p.items():
            np.testing.assert_allclose(v, q["prediction"][k], atol=1e-13)
        c = score({**PLAN, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])
        require(c["verdict"] == l["model"], "decision drift")
        o, j = q["label"][1:].split("-")
        yield {
            "offset": int(o) / 4,
            "us": (5, 24, 45)[int(j)],
            "tick": q["tick"],
            "status": c["verdict"],
            **dict(zip("ABCD", q["amps"], strict=True)),
            "max_mwb": 1000 * c["checks"]["flux_wb_turn"],
            "error_w": c["checks"]["torque_equivalent_w"],
            "min_uh": c["checks"]["min_eigen_uh"],
            "max_abs_delta_uh": c["max_delta_uh"],
            "pred_nm": p["nm"],
            "fe_nm": c["physical"]["nm"],
        }


if __name__ == "__main__":
    data = list(rows())
    with (DEST / "startup.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    for us in (5, 24, 45):
        a = [x for x in data if x["us"] == us]
        print(
            us,
            sum(x["status"] == "pass" for x in a),
            max(x["max_mwb"] for x in a),
            max(x["error_w"] for x in a),
            max(max(x[k] for k in "ABCD") for x in a),
        )
