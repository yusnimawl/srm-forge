"""Recheck voltage, edge and energy arithmetic from the three public records."""

import csv

import numpy as np

from .run import BASE, HERE, START, STOP, R, read, require, sha, timing

DEST = BASE / "m01-r30"


def comparisons():
    plan = read(HERE / "plan.json")
    receipt = read(DEST / "receipt.json")
    require(
        receipt["plan"] == sha(HERE / "plan.json")
        and receipt["attempts"] == plan["steps_ns"]
        and receipt["stop"] == "275 us limit",
        "receipt",
    )
    ref = read(DEST / "result-50.json")
    for n in plan["steps_ns"]:
        r = read(DEST / f"result-{n}.json")
        prior = read(BASE / f"m01-r23/result-{n}.json")
        edges = np.array([e["ns"] for e in r["edges"]])
        err = edges - timing(prior["samples"][-1]["request"])
        dt = (STOP - START) * 1e-9
        require(
            r["ns"] == n
            and np.array_equal(err, r["timing_ns"])
            and r["snapshots"][-1]["ns"] == STOP,
            "time",
        )
        require(
            r["samples"][0]["request"] == ref["samples"][0]["request"], "next command"
        )
        for edge in r["edges"]:
            g = np.array(edge["gates"])
            require(
                np.array_equal(
                    edge["v"], np.where(g == 3, 293, np.where(g == 0, -297, -2))
                ),
                "voltage",
            )
        heat = R * dt * np.dot(r["rms_a"], r["rms_a"])
        terminal = r["incoming_j"] - r["return_j"] - r["device_j"]
        balance = (terminal - heat - r["change_j"] - r["converted_j"]) / dt
        require(
            abs(heat - r["heat_j"]) < 1e-10
            and abs(terminal - r["terminal_j"]) < 1e-10
            and abs(balance - r["balance_w"]) < 1e-6,
            "energy",
        )
        yield {
            "step_ns": n,
            "freewheel_start_ns": edges[3],
            "freewheel_end_ns": edges[4],
            "worst_edge_ns": max(abs(err)),
            "timing_pass": bool(max(abs(err)) <= 100),
            "peak_drift_a": max(abs(np.subtract(r["peak_a"], ref["peak_a"]))),
            "rms_drift_a": max(abs(np.subtract(r["rms_a"], ref["rms_a"]))),
            "d_end_a": r["snapshots"][-1]["amps"][3],
            "converted_w": r["converted_j"] / dt,
            "balance_w": balance,
            "max_distance_a": r["max_distance_a"],
            "furthest_ns": r["furthest_ns"],
        }


if __name__ == "__main__":
    data = list(comparisons())
    with (DEST / "partial.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.5), layout="constrained")
    for ax, label, col in zip(
        axes, ["Start freewheeling", "Resume excitation"], [3, 4], strict=True
    ):
        errors = [
            read(DEST / f"result-{r['step_ns']}.json")["timing_ns"][col] for r in data
        ]
        bars = ax.bar(
            ["200", "100", "50"],
            errors,
            color=["#aa4219" if x > 100 else "#227462" for x in errors],
        )
        ax.bar_label(bars, fmt="%.1f", padding=3)
        ax.axhline(100, color="#882f33", ls="--")
        ax.set(
            title=label,
            xlabel="Step (ns)",
            ylim=(0, 130),
            ylabel="Delay beyond expected edge (ns)",
        )
    fig.suptitle("D gate timing · first partial command · 100 ns limit")
    fig.savefig(DEST / "timing.png", dpi=150)
