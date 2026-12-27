"""Verify holdout scores for the stopped proposal and coarse extremes."""

import csv

import numpy as np

from ..r5.field import score
from .plan import BASE, HERE, PLAN, chart, digest, read, require, sha

DEST = BASE / "m01-r34"


def checks():
    m = chart()
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for q, l in zip(PLAN["states"], read(DEST / "ledger.json"), strict=True):
        label, t, i = q["label"], q["tick"], np.array(q["amps"])
        f = DEST / (label + ".json")
        require(
            l["id"] == digest(q)
            and sha(f) == l["raw"]
            and sha(DEST / (label + "-check.json")) == l["comparison"],
            "files",
        )
        r = read(f)
        p = m.state(t, i)
        for k, v in p.items():
            np.testing.assert_allclose(v, q["prediction"][k], atol=1e-12)
        c = score({**PLAN, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])
        require(c["verdict"] == l["model"], "score")
        e = c["checks"]
        yield {
            "state": label,
            "tick": t,
            "ns": q["ns"],
            "verdict": c["verdict"],
            "distance_a": np.linalg.norm(i - m.u(q["theta"]))
            if q["theta"] >= m.x[0]
            else None,
            "max_mwb": e["flux_wb_turn"] * 1000,
            "error_w": e["torque_equivalent_w"],
            "min_uh": e["min_eigen_uh"],
            "b_mwb": 1000 * c["delta_psi"][1],
            "fe_nm": c["physical"]["nm"],
            "pred_nm": p["nm"],
        }


if __name__ == "__main__":
    data = list(checks())
    with (DEST / "checks.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    for d in data:
        print(
            d["state"],
            d["verdict"],
            *[round(d[k], 6) for k in ("fe_nm", "distance_a", "max_mwb", "error_w")],
        )
