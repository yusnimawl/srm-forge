"""Reconstruct the initial and regularized fits from published fields. No FE or drive replay."""

import csv

import numpy as np

from ..r31.rebuild import rows as first
from ..r37.rebuild import rows as second
from ..r44.plan import BASE, require
from ..r44.rebuild import rows
from ..r45.transfer import split
from .kernel import Potential, score

DEST = BASE / "m01-r46"


def write(name, rows):
    with (DEST / name).open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
            lineterminator="\n",
        )
        w.writeheader()
        w.writerows(rows)


def batch(check, regularized):
    prefix = "smooth-" if regularized else ""

    tests = [r for r, _, _ in split()]
    train = [
        r
        for series in [first, second, rows]
        for r, _ in series()
        if r["end"] < tests[0]["end"]
    ]
    require(len(tests) == 73 and max(r["end"] for r in train) == 1897950, "split")
    summary = []
    details = []
    for stored in (False, True):
        kind = "stored" if stored else "coenergy"
        for width in (0.07, 0.14):
            check()
            fit = Potential(train, stored, width, check, regularized)
            scores = score(fit, tests, check)
            info = {"potential": kind, "angular_scale_rad": width}
            details.extend(
                {**info, "time_us": r["end"] / 1e3, **s}
                for r, s in zip(tests, scores, strict=True)
            )
            valid = [s for s in scores if "W" in s]
            stats = {
                **info,
                "training": len(train),
                "met": sum(s["status"] == "within" for s in scores),
                "miss": sum(s["status"] == "miss" for s in scores),
                "unsupported": len(scores) - len(valid),
            }
            for key in ["mWb", "W"]:
                if valid:
                    stats["median_" + key], stats["max_" + key] = np.percentile(
                        [s[key] for s in valid], [50, 100]
                    )
            print(
                stats["potential"],
                width,
                stats["met"],
                stats["miss"],
                stats["unsupported"],
            )
            summary.append(stats)
    write(prefix + "scores.csv", summary)
    write(prefix + "fields.csv", details)

    plot(prefix)


def plot(prefix):
    import matplotlib.pyplot as plt

    with (DEST / (prefix + "fields.csv")).open() as f:
        rows = list(csv.DictReader(f))
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.5), layout="constrained", sharex=True)
    for ax, kind in zip(axes, ("coenergy", "stored"), strict=True):
        for width, color in [("0.07", "#984b32"), ("0.14", "#297765")]:
            series = [
                r
                for r in rows
                if r["potential"] == kind and r["angular_scale_rad"] == width
            ]
            points = [r for r in series if r["W"]]
            ax.scatter(
                [float(r["time_us"]) for r in points],
                [max(float(r["mWb"]), float(r["W"]) / 250) for r in points],
                s=12,
                color=color,
                label=f"{width} rad · {len(points)}/{len(series)} estimates",
            )
        ax.axhline(1, color="black", ls="--")
        if not ax.has_data() or not any(r["W"] for r in rows if r["potential"] == kind):
            ax.text(
                0.5,
                0.32,
                "No admissible inverse at either angular scale",
                ha="center",
                transform=ax.transAxes,
            )
        ax.set(yscale="log", ylabel=kind + "\nerror / limit")
        ax.legend(ncol=2, fontsize=8, loc="upper left")
        ax.margins(y=0.21)
    axes[0].set_title(
        "Fourth path · Larger of linkage and torque errors relative to their limits"
    )
    axes[1].set_xlabel("Startup time (µs)")
    fig.savefig(DEST / (prefix + "fit.png"), dpi=140)
    plt.close(fig)


def main(check=lambda: None):
    for reg in (False, True):
        batch(check, reg)


if __name__ == "__main__":
    main()
