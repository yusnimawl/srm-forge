"""Verify holdout scores and compare static voltage demand to local chart radius."""

import csv

import numpy as np

from ..r5.field import score
from ..r18.run import R
from ..r19.plan import PLAN as PRIOR
from .plan import BASE, HERE, PLAN, Chart, anchors, digest, probes, read, require, sha

DEST = BASE / "m01-r20"


def checks():
    m = Chart(list(anchors()))
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for q, l, (label, t, i) in zip(
        PLAN["states"], read(DEST / "ledger.json"), probes(m), strict=True
    ):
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
            "verdict": c["verdict"],
            "distance_a": np.linalg.norm(i - m.u(q["theta"])),
            "max_mwb": e["flux_wb_turn"] * 1000,
            "error_w": e["torque_equivalent_w"],
            "min_uh": e["min_eigen_uh"],
            "b_mwb": 1000 * c["delta_psi"][1],
            "fe_nm": c["physical"]["nm"],
            "pred_nm": p["nm"],
        }


def demand():
    # Test the very same constant-drop flux forecasts as r19. No inversion
    # beyond the chart. The required displacement is linear algebra only.
    initial = read(BASE / "m01-r18/result-50.json")["states"][-1]
    for q, a in zip(PRIOR["states"][-5:], list(anchors())[-5:], strict=True):
        us = float(q["label"].split("-")[1])
        target = np.array(initial["flux"])[2:] + (us - 180.6) * 1e-6 * (
            293 - R * np.array(initial["amps"])[2:]
        )
        np.testing.assert_allclose(target, q["prediction"]["psi"][2:], atol=1e-13)
        residual = target - np.array(a["psi"])[2:]
        h = np.array(a["h"])[2:, 2:]
        step = np.linalg.solve(h, residual)
        yield {
            "us": us,
            "c_mwb": residual[0] * 1e3,
            "d_mwb": residual[1] * 1e3,
            "dc_a": step[0],
            "dd_a": step[1],
            "distance_a": np.linalg.norm(step),
            "within_radius": np.linalg.norm(step) <= 2,
        }


if __name__ == "__main__":
    print("min uH", min(Chart(list(anchors())).bound()))
    for name, rows in [("checks", list(checks())), ("demand", list(demand()))]:
        with (DEST / (name + ".csv")).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        for r in rows:
            print(
                r.get("state", r.get("us")),
                r.get("verdict", r.get("within_radius")),
                *[
                    round(r[k], 5)
                    for k in ("distance_a", "max_mwb", "error_w", "b_mwb")
                    if k in r
                ],
            )

    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.5, 3.5), layout="constrained")
    values = list(demand())
    ax.plot(
        [r["us"] for r in values],
        [r["distance_a"] for r in values],
        color="#175848",
        marker="o",
        label="Required displacement",
    )
    ax.axhline(2, color="#ad4131", ls="--", label="Local radius")
    ax.set(
        xlabel="Nominal time from startup (µs)",
        ylabel="Current displacement (A)",
        title="Static linkage demand at the five later field anchors",
        ylim=(0, 9),
    )
    ax.grid(alpha=0.2)
    ax.legend()
    fig.savefig(DEST / "demand.png", dpi=165)
