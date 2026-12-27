"""Verify the held-out states with the saved chart. No private trace needed."""

import csv
import json

import numpy as np

from ..r5.field import score
from .cost import costs
from .plan import BASE, HERE, PLAN, Startup, digest, read, require, sha

DEST = BASE / "m01-r24"


def rows():
    m = Startup()
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for q, l in zip(PLAN["states"], read(DEST / "ledger.json"), strict=True):
        label = q["label"]
        f = DEST / (label + ".json")
        require(
            sha(f) == l["raw"]
            and l["id"] == digest(q)
            and sha(DEST / (label + "-check.json")) == l["comparison"],
            "ledger",
        )
        raw = read(f)
        p = m.state(q["tick"], np.array(q["amps"]))
        for k, v in p.items():
            np.testing.assert_allclose(q["prediction"][k], v, atol=1e-12)
        c = score({**PLAN, "mesh": raw["mesh"]["size"]}, q, raw, raw["mesh"])
        require(c["verdict"] == l["model"], "verdict")
        H = np.array(c["physical"]["h"])
        err = np.array(c["delta_psi"])
        shift = np.linalg.solve(H[2:, 2:], err[2:])
        b = err[1] - H[1, 2:] @ shift
        yield {
            "state": label,
            "ns": q["ns"],
            **dict(zip("ABCD", q["amps"], strict=True)),
            "max_mwb": max(abs(err)) * 1000,
            "error_w": c["checks"]["torque_equivalent_w"],
            "min_uh": c["checks"]["min_eigen_uh"],
            "verdict": c["verdict"],
            "cd_increment_norm_a": np.linalg.norm(shift),
            "b_equivalent_ns_at_297v": b / 297 * 1e9
            if label in ("return", "blocked")
            else None,
        }


if __name__ == "__main__":
    data = list(rows())
    with (DEST / "occupied.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    cost = costs()
    (DEST / "cost.json").write_text(json.dumps(cost, indent=2) + "\n")
    for r in data:
        print(
            r["state"],
            r["verdict"],
            *[
                round(r[k] or 0, 6)
                for k in (
                    "max_mwb",
                    "error_w",
                    "cd_increment_norm_a",
                    "b_equivalent_ns_at_297v",
                )
            ],
        )
    print(cost)
