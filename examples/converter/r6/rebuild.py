"""Reproduce local field deviations, spatial shifts and torque bounds."""

import csv
import json

import numpy as np

from ..r5.field import score
from ..r5.plan import BASE, STEP, digest, read, require, sha
from .model import DATA, Patch, certificate
from .plan import HERE

OUT = BASE / "m01-r6"


def rebuild():
    plan = read(HERE / "plan.json")
    require(
        sha(HERE / "plan.json") == read(OUT / "receipt.json")["plan"]
        and sha(HERE / "model.py") == plan["model"],
        "plan identity",
    )
    m = Patch()
    points = []

    def append(q, raw, c, label):
        w, p, h, t = m.state(q["tick"], np.array(q["amps"]))
        x = c["physical"]
        mask = np.flatnonzero(q["amps"])
        points.append(
            {
                "id": label,
                "tick": q["tick"],
                "fraction": q["fraction"],
                "nodes": raw["mesh"]["size"][1],
                "pred_j": float(w),
                "field_j": x["coenergy"],
                "pred_nm": float(t),
                "field_nm": x["nm"],
                "vw_nm": x["vw"],
                "error_w": float(t - x["nm"]) * 18961.8 * np.pi / 30,
                "max_delta_mwb": abs(p - x["psi"]).max() * 1e3,
                "model_min_uh": np.linalg.eigvalsh(h)[0] * 1e6,
                "field_min_uh": c["fe"]["min_uh"],
                "model_abc_uh": np.linalg.eigvalsh(h[np.ix_(mask, mask)])[0] * 1e6,
                "field_abc_uh": c["fe"]["active_uh"],
                "max_abs_delta_uh": abs(h - x["h"]).max() * 1e6,
            }
        )

    for x in [1, 2]:
        for tick in (35, 35.5, 36):
            name = f"I{x}-{tick}"
            raw = read(DATA / (name + ".json"))
            append(
                {"tick": tick, "amps": raw["requested"], "fraction": x - 1},
                raw,
                read(DATA / (name + "-check.json")),
                name,
            )
    for q, l in zip(plan["states"], read(OUT / "ledger.json")):
        name = q["label"]
        raw = OUT / (name + ".json")
        dst = OUT / (name + "-check.json")
        require(
            l["id"] == digest(q)
            and l["comparison"] == sha(dst)
            and l["raw"] == sha(raw),
            "receipt",
        )
        r = read(raw)
        c = score({**plan, "mesh": r["mesh"]["size"]}, q, r, r["mesh"])
        require(c["verdict"] == l["model"], "classification")
        append(q, r, c, name)
        np.testing.assert_allclose(
            points[-1]["error_w"], c["delta_nm"] * 18961.8 * np.pi / 30, atol=1e-7
        )
    return points


if __name__ == "__main__":
    rows = rebuild()
    with (OUT / "points.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    bounds = certificate()
    for key in ("I1-", "g2496-"):
        a, b, c = [
            next(r for r in rows if r["id"] == key + str(t)) for t in (35, 35.5, 36)
        ]
        bounds[key.rstrip("-")] = {
            "mean_nm": (c["field_j"] - a["field_j"]) / STEP,
            "simpson_nm": (a["field_nm"] + 4 * b["field_nm"] + c["field_nm"]) / 6,
        }
    (OUT / "bounds.json").write_text(json.dumps(bounds, indent=2) + "\n")
