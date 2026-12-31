"""Bracket first B extinction from public end states. No trajectory dispatch."""

import csv

import numpy as np

from .run import BASE, HERE, STEP, guards, read, require, restore, sha

DEST = BASE / "m01-r18"


def summary():
    model = restore()
    receipt = read(DEST / "receipt.json")
    require(
        receipt["plan"] == sha(HERE / "plan.json")
        and guards() == read(HERE / "plan.json"),
        "plan",
    )
    for ns in receipt["attempts"]:
        d = read(DEST / f"result-{ns}.json")
        hi = d["extinction_ns"]
        states = {r["ns"]: r for r in d["states"]}
        a, b = states[hi - ns], states[hi]
        require(
            a["amps"][1] > 0 and b["amps"][1] == 0 and b["residual"][1] >= 0, "event"
        )
        for r in [a, b]:
            require(r["gates"] == [0, 0, 3, 3], "gate state")
            H = model.curve(r["tick"] * STEP)
            np.testing.assert_allclose(H @ r["amps"], r["flux"], atol=1e-14)
        residual = (
            d["incoming_j"]
            - d["return_j"]
            - d["device_j"]
            - d["heat_j"]
            - d["storage_change_j"]
            - d["converted_j"]
        ) / 60e-6
        require(abs(residual - d["balance_w"]) < 1e-8 and abs(residual) < 5, "balance")
        yield {
            "step_ns": ns,
            "last_positive_ns": hi - ns,
            "first_zero_ns": hi,
            "last_positive_a": a["amps"][1],
            "induced_mwb": b["flux"][1] * 1e3,
            "gross_return_mj": d["return_j"] * 1000,
            "peak_d_a": d["peak_a"][3],
            "balance_w": d["balance_w"],
            "max_distance_a": d["max_distance_a"],
        }


if __name__ == "__main__":
    rows = list(summary())
    with (DEST / "event.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(
        max(r["last_positive_ns"] for r in rows), min(r["first_zero_ns"] for r in rows)
    )
