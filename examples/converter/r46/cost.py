"""Compare the local method's measured pace to the remaining case allowance."""

import csv

from ..r42.clocks import PITCH_NS
from ..r44.plan import BASE, read
from .rebuild import write


def estimate():
    with (BASE / "m01-r41/cost.csv").open() as f:
        pair = float(next(csv.DictReader(f))["warm_pair_s"])
    with (BASE / "m01-r45/groups.csv").open() as f:
        groups = list(csv.DictReader(f))
    with (BASE / "m01-r45/scores.csv").open() as f:
        best = min(int(r["miss"]) + int(r["unsupported"]) for r in csv.DictReader(f))
    allowance = 9000 - 3695.612673436098 - 11.63 - 11.46
    span = 256 * float(PITCH_NS)
    scenarios = [
        (
            "placement_only_r37",
            read(BASE / "m01-r37/status.json")["field_s"] * span / 550000,
        ),
        (
            "placement_only_r44",
            read(BASE / "m01-r44/status.json")["field_s"] * span / 1050000,
        ),
        ("r45_uncovered_count_per_pitch", best * 256 * pair),
        (
            "grid_replay_at_r40_pace",
            read(BASE / "m01-r40/receipt.json")["seconds"] * span / 550000,
        ),
    ]
    scenarios.extend(
        ("group_" + r["span_us"] + "_us", float(r["field_s"])) for r in groups
    )
    return [
        {
            "scenario": k,
            "seconds": v,
            "remaining_s": allowance,
            "ratio": v / allowance,
            "warm_pair_s": pair,
            "affordable_pairs_per_pitch": allowance / (256 * pair),
        }
        for k, v in scenarios
    ]


if __name__ == "__main__":
    write("cost.csv", estimate())
