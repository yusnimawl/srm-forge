"""Owner-facing plot of the accepted waveform and separate shaft windows."""

import numpy as np
from matplotlib import pyplot as plt

from .verdict import OUT, table


def draw():
    p = table(OUT, "pitch")
    t = (np.array([int(r["ns"]) for r in p]) - int(p[0]["ns"])) / 1e3
    fig, ax = plt.subplots(
        3, 1, figsize=(10, 8), height_ratios=[1, 1.85, 1.4], layout="constrained"
    )
    fig.suptitle(
        "H-7.0    /    295 V loaded    /    18,961.8 rpm    /    20 kHz",
        fontweight="bold",
    )
    w = [r for r in table(OUT, "ledger") if r["step"] == "50" and r["samples"] == "128"]
    for i, row in enumerate(w):
        v = float(row["adjusted_w"]) / 1000
        ax[0].barh(1 - i, v, color="#006653", height=0.53)
        ax[0].text(v + 0.35, 1 - i, f"{v:.3f}", va="center")
    ax[0].set(
        yticks=[1, 0],
        yticklabels=["210–246", "246–282"],
        xlim=(0, 41),
        title="Conditional shaft power by 36-pitch window  (kW)",
    )
    ax[0].axvline(30, color="#9b3900", ls="--", lw=2)
    ax[0].text(
        29.55,
        0.5,
        "30 kW minimum",
        ha="right",
        va="center",
        color="#9b3900",
        fontsize=9,
    )
    for k, c in zip("ABCD", ["#006653", "#ab4526", "#7b438a", "#b48211"], strict=True):
        ax[1].plot(t, [float(r["amps_" + k]) for r in p], color=c, label=k, lw=1.6)
    ax[1].axhline(150, ls="--", color="#444444", lw=1)
    ax[1].text(3, 154, "150 A trip", fontsize=9)
    ax[1].set(
        ylim=(0, 180),
        ylabel="Phase current (A)",
        title="Last rotor pitch at 50 ns resolution",
    )
    ax[1].legend(ncol=4, loc="upper right", frameon=False)
    ax[2].plot(t, [float(r["nm"]) for r in p], color="#006653")
    ax[2].set(xlabel="Time into pitch (µs)", ylabel="Torque (N·m)")
    for a in ax[1:]:
        a.set_xlim(0, t[-1])
        a.grid(alpha=0.15)
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "waveform.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    draw()
