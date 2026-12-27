"""Compare clock-only grouping against the measured field cost."""

import csv

import matplotlib.pyplot as plt

from .clocks import clock_sensitivity
from .schedule import BASE, DEST


def report():
    with (BASE / "m01-r41/cost.csv").open() as source:
        pair = float(next(csv.DictReader(source))["warm_pair_s"])
    values = [
        {"age_span_us": k, **r, "field_s": r["weighted_ns"] * 149 / 1100000 * pair}
        for k, r in clock_sensitivity().items()
    ]
    with (DEST / "groups.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=values[0], lineterminator="\n")
        w.writeheader()
        w.writerows(values)
    fig, ax = plt.subplots(figsize=(8, 3.6), layout="constrained")
    bars = ax.bar(
        [str(r["age_span_us"]) for r in values],
        [r["groups"] for r in values],
        color="#38745a",
    )
    ax.bar_label(bars, padding=3)
    ax.set(
        xlabel="Permitted sample age span within each group (µs)",
        ylabel="Groups",
        ylim=(0, 650),
        title="574 excluded sections · clock similarity only",
    )
    fig.savefig(DEST / "groups.png", dpi=150)


if __name__ == "__main__":
    report()
