"""Plot published tables. No private traces or solver required."""

import csv

import numpy as np

from .r54_report import DEST


def table(name):
    with (DEST / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


def plot():
    from matplotlib import pyplot as plt

    fig, axs = plt.subplots(2, 2, figsize=(12, 7.6), layout="constrained")
    fig.suptitle(
        "H-7.0   /   295 V   /   18,961.8 rpm     •     Spinning start, 50 ns",
        fontweight="bold",
        fontsize=16,
    )
    grey = "#545B64"
    green = "#006D55"
    red = "#AC4C13"
    ax = axs[0, 0]
    rows = [r for r in table("power") if r["grid_ns"] == "50"]
    for i, r in enumerate(rows):
        kw = float(r["converted_torque"]) / 1000
        ax.barh(i, kw, color=[grey, green][i], height=0.55)
        ax.text(kw + 0.4, i, f"{kw:.3f}", va="center")
    ax.set(
        yticks=[0, 1],
        yticklabels=["Sampled PI", "Encoder"],
        title="Mean conversion, 1.375–2.425 ms (kW)",
        xlim=(0, 32),
    )
    ax = axs[0, 1]
    rows = [r for r in table("angles") if r["dt"] == "50"]
    for col, name, color in [
        ("on_mwb", "Pilot", green),
        ("ideal_on_mwb", "Ideal reference", grey),
    ]:
        ax.plot(
            range(1, 5),
            [
                np.mean([float(r[col]) for r in rows if int(r["pitch"]) == n])
                for n in range(4)
            ],
            "o-",
            label=name,
            color=color,
        )
    ax.set(
        title="Mean linkage at turn-on (mWb·turn)",
        xticks=range(1, 5),
        ylim=(0, 25),
        xlabel="Complete pulse number per phase",
    )
    ax.legend(frameon=False, loc="center right")
    rows = table("wave")
    time = np.array([float(r["us"]) / 1000 for r in rows])
    ax = axs[1, 0]
    for k, color in zip("ABCD", [green, red, "#843966", "#8A770D"], strict=True):
        ax.plot(time, [float(r[k]) for r in rows], color=color, label=k, lw=1.4)
    ax.axhline(125.29, color=grey, ls="--")
    ax.text(0.04, 129, "125.29 A trip", color=grey)
    ax.set(title="Pilot phase current (A)", ylim=(0, 145))
    ax.legend(ncol=4, frameon=False, loc="upper right", fontsize=9)
    ax = axs[1, 1]
    ax.plot(time, [float(r["nm"]) for r in rows], color=green, lw=1.25)
    ax.axvspan(1.375, 2.425, color=green, alpha=0.09)
    ax.axhline(30000 / (18961.8 * np.pi / 30), ls="--", color=grey)
    ax.set(title="Electromagnetic torque (N·m)")
    ax.text(
        0.03,
        0.05,
        "Dashed line = 30 kW before shaft losses",
        transform=ax.transAxes,
        color=grey,
    )
    for ax in axs[1]:
        ax.set(xlim=(0, 2.425), xlabel="Time since start (ms)")
    for ax in axs.flat:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", alpha=0.13)
    fig.savefig(DEST / "pilot.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    plot()
