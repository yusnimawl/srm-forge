"""Re-score saved reductions and report projection errors without dispatch."""

import csv

from .pilot import BASE, decision, probes, read, require

DATA = BASE / "m01-r9"


def rows():
    for modes in (10, 30):
        pilot = read(DATA / f"pilot-{modes}.json")
        for name, q, r in probes():
            x = pilot[name]
            row = {
                "modes": modes,
                "state": name,
                "verdict": "unresolved",
                "anchor": (
                    name.startswith("I") and (modes == 30 or name.endswith(".5"))
                )
                or (modes == 30 and name == "critical"),
            }
            if "prediction" in x:
                c = decision(x["prediction"], q, r, name)
                require(x["check"]["verdict"] == c["verdict"], "verdict drift")
                row.update(
                    verdict=c["verdict"],
                    max_abs_mwb=c["checks"]["flux_wb_turn"] * 1e3,
                    torque_equivalent_w=c["checks"]["torque_equivalent_w"],
                    full_uh=c["model"]["min_uh"],
                    active_uh=c["model"]["active_uh"],
                    max_delta_uh=c["max_delta_uh"],
                    predicted_nm=x["prediction"]["nm"],
                    field_nm=r["nm"],
                    seconds=x["seconds"],
                    iterations=x["prediction"]["iterations"],
                )
            yield row


if __name__ == "__main__":
    points = list(rows())
    with (DATA / "projection.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for row in points for k in row)),
            lineterminator="\n",
        )
        w.writeheader()
        w.writerows(points)
    import matplotlib.pyplot as plt

    names = ["g1248-35.25", "g1248-35.75", "overlap", "frozen_neighbor"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), layout="constrained")
    for ax, k, limit, title in zip(
        axes,
        ["max_abs_mwb", "torque_equivalent_w"],
        [1, 250],
        ["Max phase error   ·   mWb·turn", "Absolute torque error × speed   ·   W"],
        strict=True,
    ):
        for modes, c, style in [(10, "#b33542", "x"), (30, "#057657", "o")]:
            vals = [
                next(r[k] for r in points if r["modes"] == modes and r["state"] == name)
                for name in names
            ]
            ax.scatter(
                vals, [3, 2, 1, 0], color=c, marker=style, s=62, label=f"{modes} modes"
            )
        ax.axvline(limit, color="#333", ls="--", label="limit")
        ax.set_xscale("log")
        ax.set_title(title, fontsize=12, weight="bold")
        ax.set_yticks([3, 2, 1, 0], ["35.25", "35.75", "Overlap", "Neighbor"])
        ax.set_ylim(-0.6, 3.6)
        ax.grid(axis="x", alpha=0.18)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(ncol=3, loc="upper left", bbox_to_anchor=(0, -0.13), frameon=False)
    fig.savefig(DATA / "projection.png", dpi=150)
    plt.close(fig)
