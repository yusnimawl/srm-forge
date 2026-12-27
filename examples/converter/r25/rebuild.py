"""Verify both hypotheses against the same previously unseen field references."""

import csv

import numpy as np

from ..r5.field import score
from ..r9.pilot import decision
from .plan import BASE, HERE, PLAN, Startup, digest, predict, probes, read, require, sha

DEST = BASE / "m01-r25"


def rows():
    m = Startup()
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for q, l, (label, t, i, c) in zip(
        PLAN["states"], read(DEST / "ledger.json"), probes(m), strict=True
    ):
        f = DEST / (label + ".json")
        require(
            sha(f) == l["raw"]
            and l["id"] == digest(q)
            and sha(DEST / (label + "-check.json")) == l["comparison"],
            "ledger",
        )
        raw = read(f)
        np.testing.assert_allclose(q["amps"], i, atol=1e-13)
        np.testing.assert_allclose(q["change_cd"], c, atol=1e-13)
        r = score({**PLAN, "mesh": raw["mesh"]["size"]}, q, raw, raw["mesh"])
        require(r["verdict"] == l["model"], "score")
        for name, values in (("quadratic", None), ("prediction", q["values"])):
            p = predict(m, t, i, values)
            for k, v in p.items():
                np.testing.assert_allclose(v, q[name][k], atol=1e-12)
            check = decision(q[name], q, r["physical"], label)
            e = check["checks"]
            yield {
                "case": label,
                "method": "self remainder" if values is not None else "quadratic",
                "offset": int(label[-1]) / 4,
                "tick": t,
                "C_a": i[2],
                "D_a": i[3],
                "distance_a": np.linalg.norm(i - m.u(q["theta"])),
                "max_mwb": 1000 * e["flux_wb_turn"],
                "error_w": e["torque_equivalent_w"],
                "min_uh": e["min_eigen_uh"],
                "verdict": check["verdict"],
                "b_mwb": 1000 * check["delta_psi"][1],
                "pred_nm": p["nm"],
                "fe_nm": r["physical"]["nm"],
            }


if __name__ == "__main__":
    import matplotlib.pyplot as plt

    data = list(rows())
    with (DEST / "transfer.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.7), layout="constrained")
    for j, (method, color, marker) in enumerate(
        [("quadratic", "#175848", "o"), ("self remainder", "#aa591a", "x")]
    ):
        group = [r for r in data if r["method"] == method]
        for ax, key, limit, ylabel in zip(
            axes,
            ("max_mwb", "error_w"),
            (1.0, 250.0),
            ("Phase linkage error (mWb·turn)", "Torque error × speed (W)"),
            strict=True,
        ):
            ax.scatter(
                [r["distance_a"] for r in group],
                [r[key] for r in group],
                label=method,
                marker=marker,
                color=color,
            )
            if not j:
                ax.set(yscale="log", xlabel="Distance from center (A)", ylabel=ylabel)
                ax.axhline(limit, color="#ad4131", ls="--", label="limit")
                ax.grid(alpha=0.2)
        print(
            method,
            sum(r["verdict"] == "pass" for r in group),
            max(r["max_mwb"] for r in group),
            max(r["error_w"] for r in group),
        )
    axes[0].legend()
    fig.savefig(DEST / "transfer.png", dpi=165)
