"""Price scenarios using the two most recent calibration and validation batches."""

import csv

from ..r5.plan import read
from .coverage import BASE, DEST, PITCH_NS


def estimate():
    def warm(a, b):
        records = [r for n in (a, b) for r in read(BASE / f"m01-r{n}/ledger.json")[1:]]
        return sum(r["end_s"] - r["start_s"] for r in records) / len(records)

    pair = warm(31, 37) + warm(32, 39)
    with (DEST / "sections.csv").open() as f:
        records = list(csv.DictReader(f))
    for span in (PITCH_NS, 50000, 20000):
        x = [r for r in records if float(r["partition_ns"]) == span]
        failed = [r for r in x if r["both_excluded"] == "True"]
        fraction = sum(float(r["span_ns"]) for r in failed) / (256 * PITCH_NS)
        # Scenario, not a minimum. Preserve the observed mean anchor rate.
        anchors = fraction * 256 * PITCH_NS * 149 / 1100000
        yield {
            "partition_ns": span,
            "sections": len(x),
            "excluded": len(failed),
            "excluded_fraction": fraction,
            "warm_pair_s": pair,
            "independent_pairs": anchors,
            "independent_cost_s": anchors * pair,
        }


if __name__ == "__main__":
    import matplotlib.pyplot as plt

    data = list(estimate())
    with (DEST / "cost.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    fig, ax = plt.subplots(figsize=(8, 3.6), layout="constrained")
    bars = ax.barh(
        ["Full pitch", "50 µs", "20 µs"],
        [r["excluded_fraction"] * 100 for r in data],
        color=["#984b32", "#b17933", "#297765"],
    )
    ax.bar_label(bars, fmt="%.1f%%", padding=4)
    ax.set(
        xlim=(0, 100),
        xlabel="Share of time ruled out (%)",
        title="Two saved paths · whole windows and independent sections",
    )
    ax.invert_yaxis()
    fig.savefig(DEST / "coverage.png", dpi=155)
