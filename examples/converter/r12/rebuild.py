"""Recover the zero-current magnetic patch and test turn-on regressions."""

import csv

import numpy as np

from ..r9.pilot import decision
from .patch import STEP, Linear
from .run import BASE, PLAN, digest, read, reduce_zero, require, sha

DEST = BASE / "m01-r12"


def restore():
    jets = []
    for q, l in zip(PLAN["states"], read(DEST / "ledger.json"), strict=True):
        f = DEST / (q["label"] + ".json")
        require(sha(f) == l["sha"] and digest(q) == l["id"], "receipt")
        r = read(f)
        a = reduce_zero(q, r, np.array(r["D"]))
        for k in ("h", "slope"):
            np.testing.assert_allclose(a[k], l["jet"][k], atol=1e-14)
        jets.append(a)
    return Linear(jets)


def bounds(m):
    # Matrix-valued Bezier coefficients bound the full tangent on a cell.
    for a, b in zip(m.x[:-1], m.x[1:], strict=True):
        H = [
            m.curve(a),
            m.curve(a) + (b - a) * m.curve(a, 1) / 3,
            m.curve(b) - (b - a) * m.curve(b, 1) / 3,
            m.curve(b),
        ]
        yield {
            "tick": round(a / STEP),
            "end_tick": round(b / STEP),
            "min_uh": np.linalg.eigvalsh(H).min() * 1e6,
            "max_uh": np.linalg.eigvalsh(H).max() * 1e6,
        }


def regressions(m):
    samples = [
        x for x in read(BASE / "m01-r2/result.json")["calibration"] if x["tick"] == 42
    ]
    samples.append(read(BASE / "m01-r4/turn_on.json"))
    for x in samples:
        i = np.array(x["amps"])
        p = m.state(42, i)
        c = decision(p, x, x, x["label"])
        yield {
            "label": x["label"],
            "predicted_nm": p["nm"],
            "fe_nm": x["nm"],
            "max_mwb": 1000 * c["checks"]["flux_wb_turn"],
            "torque_w": c["checks"]["torque_equivalent_w"],
            "min_uh": c["checks"]["min_eigen_uh"],
            "verdict": c["verdict"],
        }


if __name__ == "__main__":
    patch = restore()
    for name, rows in (
        ("bounds", list(bounds(patch))),
        ("turn-on", list(regressions(patch))),
    ):
        with (DEST / f"{name}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
