"""Static review figures from checkpointed data only."""

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .gears import Road, force, legs
from .models import BUSES, OUT, read
from .screen import path

PALETTE = {"H": "#007756", "O": "#a46100", "F": "#ab3372", "E": "#65578c"}
NAMES = {"H": "Study H", "O": "Open slot", "F": "Field cut", "E": "e460"}
plt.rcParams.update(
    {
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#b4b8af",
        "text.color": "#1d2923",
        "axes.labelcolor": "#35443c",
        "axes.titleweight": "bold",
        "axes.grid": True,
        "grid.alpha": 0.18,
        "axes.axisbelow": True,
        "figure.facecolor": "#fbfaf6",
        "axes.facecolor": "#fbfaf6",
    }
)


def panels(n, title, subtitle):
    fig, ax = plt.subplots(n, 3, figsize=(14.8, 3.9 * n + 1.4), squeeze=False, sharey="row")
    fig.subplots_adjust(
        left=0.064,
        right=0.983,
        bottom=0.65 / (3.9 * n + 1.4),
        top=1 - 1.28 / (3.9 * n + 1.4),
        wspace=0.1,
        hspace=0.3,
    )
    fig.text(0.063, 1 - 0.37 / (3.9 * n + 1.4), title, fontsize=19, weight="bold")
    fig.text(0.063, 1 - 0.69 / (3.9 * n + 1.4), subtitle, fontsize=11)
    for j, b in enumerate(BUSES):
        ax[0, j].set_title(str(b) + " V loaded", loc="left")
    return fig, ax


def save(fig, name):
    fig.savefig(OUT / (name + ".png"), dpi=155)
    plt.close(fig)


def main():
    ms = [m for m in read(OUT / "motors.json") if "id" in m]
    summary = read(OUT / "coverage.json")
    cases = summary["coupled"]
    fig, axes = panels(
        2,
        "Shaft estimates for each 7 kg motor",
        "Lines show independent-phase estimates with a loss allowance from saved data. Diamonds pass coupled checks. Crosses remain unresolved.",
    )
    for j, b in enumerate(BUSES):
        for k, col in PALETTE.items():
            m = next(x for x in ms if x["id"] == k + "-7.0")
            rows = read(path(m, b))
            for i, y in enumerate(["shaft_nm", "shaft_w"]):
                a = axes[i, j]
                a.plot(
                    [r["rpm"] / 1000 for r in rows],
                    [r.get(y, np.nan) / (1000 if i else 1) for r in rows],
                    lw=2,
                    c=col,
                    label=NAMES[k],
                )
                a.set(xlim=(0, 20.4), xlabel="Motor speed (thousand rpm)", xticks=[0, 5, 10, 15, 20])
                if not j:
                    a.set_ylabel(["Shaft torque (N·m)", "Shaft power (kW)"][i])
                for c in cases:
                    if c["bus"] != b or c["id"] != m["id"] or "shaft_nm" not in c:
                        continue
                    yv = c["shaft_w"][0] / 1000 if i else c["shaft_nm"]
                    marker = "D" if c["valid"] and c["spread_w"] <= 50 else "x"
                    a.plot(c["rpm"] / 1000, yv, marker, ms=7, mec="#182b20", color=col, zorder=9)
        axes[1, j].axhline(30, color="#333", ls="--", lw=1)
        axes[1, j].axhline(32, color="#555", ls=":", lw=1)
    axes[0, 0].legend(frameon=False, fontsize=9)
    save(fig, "speed")
    # All masses, each physical motor has an independent curve.
    fig, axes = panels(
        2,
        "How much does the stack change the result?",
        "Peak over sampled speeds. Dots are screens, diamonds are the highest supported coupled samples by motor. Vertical line marks 7 kg.",
    )
    for j, b in enumerate(BUSES):
        for k, col in PALETTE.items():
            rows = sorted(
                [r for r in summary["summary"] if r["bus"] == b and r["id"][0] == k], key=lambda r: r["kg"]
            )
            for i, metric in enumerate(["peak_w", "peak_nm"]):
                a = axes[i, j]
                a.plot(
                    [r["kg"] for r in rows],
                    [r[metric] / (1 if i else 1000) for r in rows],
                    ".-",
                    label=NAMES[k],
                    c=col,
                )
                a.set(xlabel="Active mass (kg)", xlim=(6.83, 9.7))
                if not j:
                    a.set_ylabel(["Maximum shaft kW", "Maximum shaft N·m"][i])
                for r in rows:
                    dots = [
                        c
                        for c in cases
                        if c["bus"] == b and c["id"] == r["id"] and c["valid"] and c["spread_w"] <= 50
                    ]
                    if dots:
                        y = max([c["shaft_nm"] if i else c["shaft_w"][0] / 1000 for c in dots])
                        a.plot(r["kg"], y, "D", ms=7, mec="#182b20", color=col, zorder=9)
        for a in axes[:, j]:
            a.axvline(7, color="#666", lw=0.85, ls=":")
        axes[0, j].axhline(30, color="#333", ls="--", lw=1)
    axes[0, 0].legend(frameon=False, fontsize=9)
    save(fig, "mass")
    # Fixed hardware along each curve. The scaled variants use their own winding resistance.
    for sec, name in NAMES.items():
        fig, axes = panels(
            2,
            name + "   /   Fixed hardware at each active mass",
            "Each line is an independent-phase screen of one stack. Dashed lines show the original stack. Dots show accepted coupled cases.",
        )
        for j, b in enumerate(BUSES):
            colors = ["#202321", "#8d3776", "#bd6230", "#956706", "#607a29", "#24734b", "#43554e"]
            for m, col in zip([x for x in ms if x["section"] == sec], colors, strict=True):
                rows = read(path(m, b))
                for i, key in enumerate(("shaft_nm", "shaft_w")):
                    a = axes[i, j]
                    orig = m["id"].endswith("original")
                    a.plot(
                        [r["rpm"] / 1000 for r in rows],
                        [r.get(key, np.nan) / (1 if not i else 1000) for r in rows],
                        color=col,
                        ls="--" if orig else "-",
                        lw=1.6,
                        label=f"{m['kg']:.3f} kg" if orig else f"{m['kg']:.1f} kg",
                    )
                    for c in cases:
                        if c["id"] == m["id"] and c["bus"] == b and c["valid"] and c["spread_w"] <= 50:
                            a.plot(
                                c["rpm"] / 1000,
                                c["shaft_w"][0] / 1000 if i else c["shaft_nm"],
                                "o",
                                color=col,
                                mec="black",
                            )
                    a.set(xlim=(0, 20.4), xlabel="Motor speed (thousand rpm)", xticks=[0, 5, 10, 15, 20])
                    if not j:
                        a.set_ylabel(["Shaft torque (N·m)", "Shaft power (kW)"][i])
            for target in [30, 32]:
                axes[1, j].axhline(target, color="#565656", ls=":", lw=0.8)
        axes[1, 0].legend(frameon=False, fontsize=8, ncol=2, loc="lower right")
        save(fig, "stack-" + sec)
    if not (OUT / "fine-gears.json").exists():
        gear = read(OUT / "gearbox.json")
        fine = None
    else:
        gear = [x for x in read(OUT / "fine-gears.json") if x["label"] == "refined"]
        fine = read(OUT / "fine-curves.json")
    name = "H-7.0"
    m = next(x for x in ms if x["id"] == name)
    road = Road()
    fig, axes = panels(
        1,
        "Rear tyre pull with the 7 kg Study H motor",
        "Screen only, 300 kg loaded and 93% driveline efficiency. Markers show upshifts. Drive force falls to zero for 0.25 s per shift.",
    )
    for j, b in enumerate(BUSES):
        a = axes[0, j]
        curve = fine[j] if fine else read(path(m, b))
        for r in gear:
            if r["id"] != name or r["method"] != "all" or r["bus"] != b:
                continue
            color = ["#a46100", "#007756", "#ab3372"][r["n"] - 1]
            for i, (ratio, x, y) in enumerate(legs(r["ratios"], r["shifts"], road, 50, 150)):
                v = np.linspace(x, y, 200)
                vals = force(curve, ratio, v, road)
                a.plot(
                    v,
                    vals,
                    color=color,
                    label=" → ".join(map(str, r["ratios"])) if not i else None,
                    lw=2,
                    ls=[":", "-", "--"][r["n"] - 1],
                    zorder=4 - r["n"],
                )
                if y < 150:
                    a.plot(y, vals[-1], "o", color=color, ms=4)
                    a.plot([y, y, road.coast(y)], [vals[-1], 0, 0], lw=1, color=color, alpha=0.6, ls=":")
        v = np.linspace(50, 150)
        a.plot(v, road.resistance(v), c="#242622", lw=1.6, label="Road load")
        a.set(xlabel="Road speed (km/h)", xlim=(48, 152), ylim=(0, 2420))
        if not j:
            a.set_ylabel("Force (N)")
        a.legend(frameon=False, fontsize=9)
    save(fig, "force")


if __name__ == "__main__":
    main()
