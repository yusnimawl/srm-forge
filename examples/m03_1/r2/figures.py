"""Owner-facing charts from the development and resolution tables."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def current(path, rows):
    fig, (a, b) = plt.subplots(
        1, 2, figsize=(11.4, 4.9), gridspec_kw={"width_ratios": [1.55, 1]}
    )
    fig.subplots_adjust(left=0.15, bottom=0.18, top=0.74, wspace=0.35, right=0.96)
    fig.text(
        0.035,
        0.91,
        "Does shortening the stack change the decision?",
        fontsize=17,
        weight="bold",
    )
    fig.text(
        0.035,
        0.837,
        "295 V loaded    /    Fixed windings    /    One map-selected command per point",
        fontsize=11,
    )
    for ax in a, b:
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.grid(axis="x", color="#dddddd")
        ax.tick_params(axis="y", length=0)
        ax.set_axisbelow(True)
    a.set_title(
        "Phase RMS density at 6,630 rpm", fontsize=11, weight="bold", loc="left"
    )
    a.axvline(20, linestyle=":", color="#b64a30")
    labels = []
    for i, r in enumerate(rows[:8]):
        labels.append(
            r["family"]
            + "   "
            + {"near": "Near", "deep": "Deep", "survivor": "Survivor"}[r["class"]]
        )
        a.scatter(
            r["fast_j"], i, s=32, color="#226451", label="Map" if i == 0 else None
        )
        if r["settled"]:
            a.plot(
                [r["fast_j"], r["j_a_mm2"]], [i, i], lw=1.5, color="#777777", zorder=0
            )
            a.scatter(
                r["j_a_mm2"],
                i,
                s=32,
                color="#b64a30",
                label="Coupled" if i == 0 else None,
            )
        else:
            a.text(21, i, "Unsettled", va="center", fontsize=9, color="#444444")
    a.set_yticks(range(8), labels)
    a.set_ylim(7.55, -0.55)
    a.set_xlim(10.5, 28)
    a.legend(loc="upper left", frameon=False)
    a.set_xlabel("A/mm²    ·    limit 20")
    b.set_title("6/4 at 14,851.2 rpm", loc="left", fontsize=11, weight="bold")
    b.axvline(30, linestyle=":", color="#b64a30")
    for j, r in enumerate(rows[8:]):
        for offset, name, color in (
            (-0.12, "fast_shaft_w", "#226451"),
            (0.12, "field_shaft_w", "#b64a30"),
        ):
            v = r[name] / 1000
            b.barh(j + offset, v, height=0.21, color=color)
            b.text(
                v - 0.5,
                j + offset,
                f"{v:.3f}",
                color="white",
                ha="right",
                va="center",
                weight="bold",
                fontsize=10,
            )
    b.set_ylim(1.55, -0.55)
    b.set_yticks([0, 1], ["Survivor", "Shorter\nchild"])
    b.set_xlim(0, 32)
    b.set_xlabel("Shaft kW    ·    minimum above 30")
    fig.text(
        0.15,
        0.035,
        "Neither receiving case clears 30 kW. The shorter child cannot label the original longer motor.",
        fontsize=10,
    )
    fig.savefig(path / "comparison.png", dpi=155)
    plt.close(fig)
