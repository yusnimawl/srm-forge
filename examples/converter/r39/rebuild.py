"""Verify holdout scores for eleven carrier periods."""

import csv

import numpy as np

from ..r5.field import score
from ..r31.plan import RATE, STEP
from ..r32.envelope import controls
from .plan import BASE, HERE, PLAN, chart, digest, read, require, sha

DEST = BASE / "m01-r39"


def checks():
    m = chart()
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for j, (q, l) in enumerate(
        zip(PLAN["states"], read(DEST / "ledger.json"), strict=True)
    ):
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
        alt = score(
            {**PLAN, "mesh": r["mesh"]["size"]},
            {**q, "prediction": q["other"], "sha256": q["other_hash"]},
            r,
            r["mesh"],
        )
        e = c["checks"]
        a, b = m.x[j : j + 2]
        # Fixed-current derivative checks are inside the cell. Current differences
        # check the signed polynomial mathematically, including at open phases.
        eps = 2e-8
        torque = (
            m.state(t + eps / STEP, i)["joule"] - m.state(t - eps / STEP, i)["joule"]
        ) / (2 * eps)
        dx = 1e-4
        plus = [m.state(t, i + d) for d in dx * np.eye(4)]
        minus = [m.state(t, i - d) for d in dx * np.eye(4)]
        grad = np.array(
            [
                (x["joule"] - y["joule"]) / (2 * dx)
                for x, y in zip(plus, minus, strict=True)
            ]
        )
        H = np.column_stack(
            [(x["psi"] - y["psi"]) / (2 * dx) for x, y in zip(plus, minus, strict=True)]
        )
        poly = controls(m, j, m.u(a), m.u(b))
        yield {
            "spline": alt["verdict"],
            "spline_w": alt["checks"]["torque_equivalent_w"],
            "spline_mwb": alt["checks"]["flux_wb_turn"] * 1000,
            "us": t / RATE * 1e6,
            "chord_low_nm": min(poly),
            "chord_high_nm": max(poly),
            "derivative_nm": abs(p["nm"] - torque),
            "gradient_wb_turn": max(abs(grad - p["psi"])),
            "jacobian_error_h": np.max(abs(H - p["h"])),
            "state": label,
            "tick": t,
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
    limits = read(BASE / "m01-r3/freeze.json")["limits"]
    print(
        "spline passes",
        sum(r["spline"] == "pass" for r in data),
        "worst W",
        max(r["spline_w"] for r in data),
    )
    print("lower bound uH", min(chart().bound()))
    print("pass", sum(d["verdict"] == "pass" for d in data), "of", len(data))
    for key in (
        "chord_low_nm",
        "chord_high_nm",
        "max_mwb",
        "error_w",
        "min_uh",
        "derivative_nm",
        "gradient_wb_turn",
        "jacobian_error_h",
    ):
        f = min if key in ("chord_low_nm", "min_uh") else max
        worst = f(data, key=lambda r: r[key])
        print(key, worst["state"], worst[key])
        if key in limits:
            require(worst[key] <= limits[key], "derivatives")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 1, figsize=(9, 5), sharex=True, layout="constrained")
    for ax, k, label, lim in zip(
        axes,
        ["error_w", "max_mwb"],
        ["Torque error × speed (W)", "Linkage error (mWb·turn)"],
        [250, 1],
        strict=True,
    ):
        ax.scatter(
            [d["us"] for d in data],
            [d[k] for d in data],
            s=15,
            c=["#26715a" if d[k] <= lim else "#b63329" for d in data],
        )
        ax.axhline(lim, ls="--", lw=1, color="#b63329")
        ax.set_yscale("log")
        ax.set_ylabel(label)
        ax.grid(alpha=0.16)
    axes[0].set_title("Independent displaced current checks · dashed lines show limits")
    axes[1].set_xlabel("Time since spinning startup (µs)")
    fig.savefig(DEST / "checks.png", dpi=150)
