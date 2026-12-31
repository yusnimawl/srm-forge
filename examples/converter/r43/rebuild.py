"""Recompute both fixed-current comparisons from the same twelve fields."""

import csv

import numpy as np

from ..r5.field import score
from .plan import BASE, HERE, PLAN, digest, inverse, models, read, require, sha, state

DEST = BASE / "m01-r43"


def records():
    pair = models()
    require(
        read(DEST / "receipt.json")["plan"] == sha(HERE / "plan.json"), "registration"
    )
    for q, item in zip(PLAN["states"], read(DEST / "ledger.json"), strict=True):
        f = DEST / (q["label"] + ".json")
        require(
            sha(f) == item["raw"]
            and digest(q) == item["id"]
            and sha(DEST / (q["label"] + "-check.json")) == item["comparison"],
            "ledger",
        )
        r = read(f)
        for key, which, fn in [
            ("prediction", "sha256", state),
            ("other", "other_hash", inverse),
        ]:
            c = score(
                {**PLAN, "mesh": r["mesh"]["size"]},
                {**q, "prediction": q[key], "sha256": q[which]},
                r,
                r["mesh"],
            )
            p = fn(pair, q["theta"], np.array(q["amps"]))
            for k, val in p.items():
                np.testing.assert_allclose(val, q[key][k], atol=1e-10)
            e = c["checks"]
            yield {
                "case": q["label"],
                "method": fn.__name__,
                "verdict": c["verdict"],
                "mwb": e["flux_wb_turn"] * 1e3,
                "equivalent_w": e["torque_equivalent_w"],
                "min_uh": e["min_eigen_uh"],
                "nm": p["nm"],
                "fe_nm": c["physical"]["nm"],
            }


if __name__ == "__main__":
    import matplotlib.pyplot as plt

    data = list(records())
    with (DEST / "checks.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    fig, axes = plt.subplots(2, 1, sharex=True, layout="constrained", figsize=(8.5, 5))
    for k, label, color in [
        ("state", "Coenergy", "#327558"),
        ("inverse", "Stored energy", "#ac5925"),
    ]:
        rows = [r for r in data if r["method"] == k]
        print(
            k,
            sum(r["verdict"] == "pass" for r in rows),
            max(r["mwb"] for r in rows),
            max(r["equivalent_w"] for r in rows),
            min(r["min_uh"] for r in rows),
        )
        for ax, name, lim, units in zip(
            axes,
            ["equivalent_w", "mwb"],
            [250, 1],
            ["Torque error × speed (W)", "Linkage error (mWb·turn)"],
            strict=True,
        ):
            ax.plot(
                [r["case"][1:] for r in rows],
                [r[name] for r in rows],
                "o-",
                label=label,
                color=color,
            )
            ax.set_ylabel(units)
            ax.set_yscale("log")
            ax.axhline(lim, ls="--", color="#8f3e27")
    axes[0].legend(ncol=2)
    axes[1].set_xlabel("Angle expressed as startup time (µs) · static tests")
    fig.savefig(DEST / "checks.png", dpi=150)
