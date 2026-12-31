"""Price complete histories at the measured field rate. No solver dispatch."""

import csv
import itertools
from collections import defaultdict
from fractions import Fraction

import numpy as np

from ..r41.coverage import BASE, PERIOD, RADIUS, require
from ..r42.clocks import PITCH_NS, SECTIONS, SPANS_US, minimum_groups, section_signature
from .transfer import compare, split

DEST = BASE / "m01-r45"


def write(name, rows):
    with (DEST / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def clocks():
    ages = sorted(
        (k * PITCH_NS + Fraction(j * PERIOD, 4)) % PERIOD
        for k in range(3, 67)
        for j in range(4)
    )
    require(len(set(ages)) == 256, "repeat")
    gap = min(b - a for a, b in zip(ages, [*ages[1:], ages[0] + PERIOD], strict=True))
    return float(gap), (PITCH_NS / PERIOD).denominator


def price():
    # Extend the earlier hypothetical grouping to *all* sections at 20 us.
    with (BASE / "m01-r41/cost.csv").open() as f:
        rate = float(next(csv.DictReader(f))["warm_pair_s"]) * 149 / 1100000
    buckets = defaultdict(list)
    with SECTIONS.open() as f:
        for row in csv.DictReader(f):
            if Fraction(row["partition_ns"]) != 20000:
                continue
            start = Fraction(row["start_ns"])
            age, masks = section_signature(
                start, int(row["shift_pitches"]), Fraction(row["offset"])
            )
            buckets[(start, float(row["span_ns"]), masks)].append(age)
    require(sum(map(len, buckets.values())) == 6912, "sections")
    for span in SPANS_US:
        counts = [
            (width, minimum_groups(ages, int(span * 1000)))
            for (_, width, _), ages in buckets.items()
        ]
        ns = sum(w * n for w, n in counts)
        yield {
            "span_us": span,
            "groups": sum(n for _, n in counts),
            "equivalent_pitches": ns / float(PITCH_NS),
            "field_s": ns * rate,
        }


def history(r, ends, jets):
    """Score the older smooth center two pitches earlier on matching mask histories."""
    age, m = section_signature(Fraction(r["end"]), 0, 0)
    a, n = section_signature(Fraction(r["end"]), -2, 0)
    i = np.array(r["amps"])
    u, _, p, h = ends[1]
    z = i - u
    q, w1, p1, h1 = jets[1]
    b = i - q
    t = (w1 + p1 @ b + b @ h1 @ b / 2).imag / 1e-20
    return {
        "us": r["end"] / 1000,
        "same_masks": m == n,
        "age_difference_us": float(age - a) / 1000,
        "distance_A": np.linalg.norm(z),
        "error_mWb": max(abs(p + h @ z - r["psi"])) * 1e3,
        "error_W": abs(t - r["physical"]["nm"]) * 18961.8 * np.pi / 30,
    }


def main():
    import matplotlib.pyplot as plt

    samples = list(split())
    data = [compare(*args) for args in samples]
    write("history.csv", [history(*args) for args in samples])
    write("transfer.csv", data)
    summary = []
    for key in data[0]:
        if not key.endswith(("_co", "_stored")):
            continue
        valid = [r for r in data if r[key] in {"within", "miss"}]
        summary.append(
            {
                "method": key,
                "met": sum(r[key] == "within" for r in valid),
                "miss": sum(r[key] == "miss" for r in valid),
                "unsupported": len(data) - len(valid),
                "worst_W": max(r[key + "_W"] for r in valid),
                "worst_mWb": max(r[key + "_mWb"] for r in valid),
            }
        )
    write("scores.csv", summary)
    scenario = list(price())
    write("groups.csv", scenario)
    print("phase spacing ns, recurrence pitches", clocks())
    print(
        "min and median nearest A",
        [
            (min(r[k] for r in data), np.median([r[k] for r in data]))
            for k in ("near2_A", "near3_A")
        ],
    )
    print(
        "changes of segment",
        sum(a["pair3"] != b["pair3"] for a, b in itertools.pairwise(data)),
    )
    fig, axs = plt.subplots(2, 1, layout="constrained", figsize=(9, 5.5), sharex=True)
    for n, color in [(2, "#984b32"), (3, "#297765")]:
        key = f"segment{n}_stored"
        t = [r["us"] for r in data]
        axs[0].plot(t, [r[f"near{n}_A"] for r in data], color=color, label=f"{n} paths")
        axs[1].scatter(
            t,
            [
                max(r[key + "_W"] / 250, r[key + "_mWb"])
                if r[key + "_W"] is not None
                else np.nan
                for r in data
            ],
            s=12,
            color=color,
        )
    axs[0].axhline(RADIUS, color="black", ls="--", label="Local radius")
    axs[0].legend(ncol=3)
    axs[0].set(
        title="Fourth current path · Nearest center and stored energy segment estimates",
        ylabel="Distance (A)",
    )
    axs[1].axhline(1, color="black", ls="--")
    axs[1].set(
        yscale="log",
        ylabel="Worst error / limit",
        xlabel="Startup time (µs) · Missing estimates failed a guard or had no segment",
    )
    fig.savefig(DEST / "transfer.png", dpi=145)
    plt.close(fig)


if __name__ == "__main__":
    main()
