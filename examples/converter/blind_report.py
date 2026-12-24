"""Recheck published r4 fields and rebuild the table and figure without a field worker."""

import csv

import numpy as np

from .r4.checks import (
    BASE,
    HERE,
    OMEGA,
    PRED,
    angular,
    compare,
    digest,
    read,
    require,
    sha,
    verify,
)

OUT = BASE / "m01-r4"


def records():
    plan = read(HERE / "plan.json")
    status = read(OUT / "status.json")
    identity = status["identity"]
    require(
        sha(HERE / "plan.json") == identity["plan"] and plan["predictions"] == PRED,
        "plan drift",
    )
    for name, key in identity["files"].items():
        require(sha(HERE / name) == key, "code drift")
    ledger = read(OUT / "ledger.json")
    require(
        len(ledger) == status["attempts"] == 4 and status["field_s"] < 300,
        "incomplete run",
    )
    require(sha(OUT / "angular.json") == plan["angular"], "fixture drift")
    a = angular()
    for row, saved in zip(a["rows"], read(OUT / "angular.json")["rows"], strict=True):
        for key in row:
            np.testing.assert_allclose(row[key], saved[key], atol=1e-9)
    for q, item, entry in zip(plan["states"], verify(), ledger, strict=True):
        name = q["label"]
        raw = OUT / f"{name}.json"
        check = OUT / f"{name}-check.json"
        require(entry["state"] == q and digest(q) == entry["state_sha256"], name)
        require(item["sha256"] == entry["prediction_hash"], name)
        require(
            sha(raw) == entry["raw_sha256"]
            and sha(check) == entry["comparison_sha256"],
            name,
        )
        f, saved = read(raw), read(check)
        c = compare(item, f)
        require(
            saved["raw"] == f
            and saved["verdict"] == c["verdict"] == entry["verdict"] == "pass",
            name,
        )
        for key in ("model", "fe", "checks", "roundoff"):
            for k in c[key]:
                np.testing.assert_allclose(
                    c[key][k], saved[key][k], rtol=1e-9, atol=1e-18
                )
        for key in ("delta_psi", "delta_nm", "delta_h", "max_delta_uh"):
            np.testing.assert_allclose(c[key], saved[key], atol=1e-15)
        yield {
            "state": name,
            "tick": q["tick"],
            "active": c["active"],
            "verdict": c["verdict"],
            **{f"i_{p}_a": i for p, i in zip("ABCD", q["amps"], strict=True)},
            **{
                f"delta_{p}_wb_turn": d
                for p, d in zip("ABCD", c["delta_psi"], strict=True)
            },
            "max_abs_mwb_turn": c["checks"]["flux_wb_turn"] * 1000,
            "model_nm": item["prediction"]["nm"],
            "fe_nm": f["nm"],
            "delta_nm": c["delta_nm"],
            "delta_w": c["delta_nm"] * OMEGA,
            **{
                f"{side}_{k}": v
                for side in ("model", "fe")
                for k, v in saved[side].items()
            },
            "max_abs_delta_uh": c["max_delta_uh"],
            "seconds": entry["seconds"],
        }


def plot(rows):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(11, 6.5), layout="constrained")
    fig.suptitle(
        "M01-r4    /    Four static passes, one angular blocker",
        fontsize=18,
        weight="bold",
    )
    green, orange, red = "#087556", "#ab580c", "#b62e48"
    labels = [r["state"].replace("_", " ") for r in rows]
    for ax, key, title, limit in zip(
        axes[0],
        ["max_abs_mwb_turn", "delta_w"],
        [
            "Largest phase error   ·   mWb·turn   /   limit 1",
            "Absolute torque error × speed   ·   W   /   limit 250",
        ],
        [1, 250],
        strict=True,
    ):
        x = [abs(r[key]) for r in rows]
        ax.barh(labels, x, color=green, height=0.5)
        ax.invert_yaxis()
        ax.set_xlim(0, max(x) * 1.4)
        for y, v in enumerate(x):
            ax.text(
                v + max(x) * 0.02,
                y,
                f"{v:.6f}" if limit == 1 else f"{v:.3f}",
                va="center",
            )
        ax.set_title(title, loc="left", fontsize=11, weight="bold")
    states = read(OUT / "angular.json")["rows"]
    ticks = [str(r["tick"]) for r in states]
    for ax, key, title in zip(
        axes[1],
        ["nm", "min_uh"],
        ["Model torque   ·   N·m", "Full minimum eigenvalue   ·   µH"],
        strict=True,
    ):
        x = [r[key] for r in states]
        bars = ax.bar(
            ticks,
            x,
            color=[red if v > 280 and key == "nm" or v < 0 else orange for v in x],
            width=0.42,
        )
        ax.bar_label(bars, fmt="%.2f", padding=3)
        ax.margins(y=0.20)
        ax.axhline(0, color="#504e48", lw=0.8)
        ax.set_xlabel("Mechanical tick   ·   same fixed current   ·   model only")
        ax.set_title(title, loc="left", fontsize=11, weight="bold")
    for ax in axes.flat:
        ax.spines[["right", "top"]].set_visible(False)
        ax.tick_params(length=0, pad=7)
    fig.savefig(OUT / "comparison.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    data = list(records())
    with (OUT / "results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    plot(data)
