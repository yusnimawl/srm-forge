"""Recreate the receiving-point figures entirely from published CSV evidence."""

import numpy as np
from matplotlib import pyplot as plt

from .plan import OUT
from .report import rows

COLORS = ("#07725a", "#c24b11", "#803c75", "#8c6c00")


def layout(title, labels):
    fig, axes = plt.subplots(
        len(labels), 1, figsize=(10, 2.3 * len(labels) + 1), layout="constrained"
    )
    fig.suptitle(title, fontweight="bold", fontsize=15)
    for a, label in zip(axes, labels, strict=True):
        a.set_ylabel(label)
        a.spines[["top", "right"]].set_visible(False)
        a.grid(axis="y", alpha=0.2)
        a.margins(x=0)
    return fig, axes


def draw():
    z = np.genfromtxt(OUT / "pitch.csv", delimiter=",", names=True)
    t = (z["ns"] - z["ns"][0]) / 1000
    fig, ax = layout(
        "H-7.0   /   14,851.2 rpm   /   295 V   /   final rotor pitch",
        ["Phase current (A)", "Phase D paths (A)", "DC link (A)", "Torque (N·m)"],
    )
    for p, c in zip("ABCD", COLORS, strict=True):
        ax[0].plot(t, z[p + "_phase"], color=c, label=p)
    for k, c, style in zip(
        ["U", "L", "D1", "D2"], COLORS, ["-", "--", "-.", ":"], strict=True
    ):
        ax[1].plot(t, z["D_" + k], label=k, color=c, ls=style, lw=1.9)
    for a in ax[:2]:
        a.legend(ncol=4, loc="upper right", frameon=False)
        a.set_ylim(-3, 192)
    ax[2].plot(t, z["link_a"], color=COLORS[2])
    ax[2].axhline(0, color="0.4", lw=0.7)
    ax[3].plot(t, z["nm"], color=COLORS[0])
    ax[3].set_xlabel("Time from first sample (µs)")
    fig.savefig(OUT / "waveform.png", dpi=155)
    plt.close(fig)
    z = np.genfromtxt(OUT / "trend.csv", delimiter=",", names=True)
    fig, ax = layout(
        "M02   /   settling and adjusted shaft output",
        ["Conversion (kW)", "Phase peak (A)", "Shaft power (kW)"],
    )
    for a, key, factor in [(ax[0], "conversion_w", 0.001), (ax[1], "peak_a", 1)]:
        a.axvspan(90, 150, color=COLORS[0], alpha=0.09)
        a.axvspan(150, 210, color=COLORS[0], alpha=0.18)
        a.axvline(38, color=COLORS[1], lw=1, ls="--")
        a.plot(z["pitch"], z[key] * factor, color=COLORS[0], lw=1.6)
        a.set_xticks([2, 38, 60, 90, 120, 150, 180, 210])
    ax[0].text(42, 24, "Longer C and D freewheel", color=COLORS[1])
    ax[0].text(120, 24, "Window 1", ha="center")
    ax[0].text(180, 24, "Window 2", ha="center")
    ax[1].axhline(150, color=COLORS[1], ls=":")
    ax[1].set_xlabel("End of each two-pitch interval")
    values = [
        float(x["adjusted_w"]) / 1000
        for x in rows(OUT / "ledger.csv")
        if x["samples"] == "128" and x["step"] == "50"
    ]
    labels = ["Window 1", "Window 2"]
    ax[2].barh([1, 0], values, color=COLORS[0], height=0.56)
    for y, v in zip([1, 0], values, strict=True):
        ax[2].text(v + 0.35, y, f"{v:.3f}", va="center", fontweight="bold")
    ax[2].set(yticks=[1, 0], yticklabels=labels, xlim=(0, 36), ylim=(-0.5, 1.8))
    ax[2].axvline(30, color=COLORS[1], ls="--")
    ax[2].text(29.6, 1.46, "30 kW minimum", color=COLORS[1], ha="right")
    fig.savefig(OUT / "settling.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    draw()
