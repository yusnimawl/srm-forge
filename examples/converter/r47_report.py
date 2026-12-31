"""Audit the opposite carrier startup and forecast the remaining fixed-case cost."""

import csv
import math

import numpy as np

from .r40.rebuild import verify_energy, verify_events
from .r41.coverage import PERIOD, mask
from .r47.plan import ON, START, STOP
from .r47_retry import (
    BASE,
    CEILING,
    DEST,
    EVIDENCE,
    PLAN,
    PRIOR,
    read,
    recover,
    require,
    sha,
)

PITCH = 1e7 / 18961.8
CHARGED = PRIOR + 444.70 + 13.46


def write(name, rows):
    with (EVIDENCE / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def audit_dense(ns, r):
    f = DEST / f"trace-{ns}.npz"
    require(sha(f) == r["basis_sha"], "dense source")
    with np.load(f) as d:
        require(
            np.array_equal(d["ns"], np.arange(ON + ns, STOP + ns, ns)), "dense steps"
        )
        i = d["amps"]
        old = np.vstack((np.zeros(4), i[:-1]))
        rms = np.sqrt(
            np.sum(old**2 + old * i + i**2, axis=0) * ns / (3 * (STOP - START))
        )
        require(
            np.allclose(rms, r["rms_a"], rtol=0, atol=1e-10)
            and np.array_equal(i.max(axis=0), r["peak_a"]),
            "dense current",
        )
        require(
            np.array_equal(d["active"], i > 0)
            and np.all(d["pivots"][d["active"]] > 1e-6)
            and np.max(d["distance_a"]) <= 1.27,
            "dense support",
        )
        require(
            np.array_equal(
                d["conducting"],
                d["matrix"] * d["active"][:, :, None] * d["active"][:, None, :],
            ),
            "matrix",
        )
        require(
            abs(np.sum((i + old) * d["voltage"]) * ns * 0.5e-9 - r["terminal_j"])
            < 1e-10,
            "terminal",
        )


def grid(private=False):
    receipt = read(EVIDENCE / "replay.json")
    require(receipt["stop"] == "completed", "replay")
    ref = read(EVIDENCE / "result-50.json")
    for ns, item in zip(PLAN["grids"], receipt["attempts"], strict=True):
        f = EVIDENCE / f"result-{ns}.json"
        require(item["step_ns"] == ns and sha(f) == item["raw"], "grid hash")
        r = read(f)
        if private:
            audit_dense(ns, r)
        delay, _ = verify_events(
            r, {"snapshots": [{"gates": [0] * 4}]}, START, STOP, 50000, 600, 200
        )
        _, balance = verify_energy(r, (STOP - START) * 1e-9, PLAN["resistance"], 5)
        scale = np.sqrt((STOP - START) / STOP)
        yield {
            "grid_ns": ns,
            "timing_ns": delay,
            "within_100ns": delay <= 100,
            "converted_startup_W": r["converted_j"] / (STOP * 1e-9),
            "max_A": max(r["peak_a"]),
            "peak_drift_A": max(abs(np.subtract(r["peak_a"], ref["peak_a"]))),
            "rms_drift_A": scale * max(abs(np.subtract(r["rms_a"], ref["rms_a"]))),
            "balance_after_latch_W": balance,
            "distance_A": r["max_distance_a"],
            "runtime_s": item["end_s"] - item["start_s"],
        }


def timings():
    ledger = read(EVIDENCE / "ledger.json")
    checks = read(EVIDENCE / "frozen.json")
    assert len(ledger) == 2 * len(checks) + 1
    for a, b in zip(ledger[: len(checks)], ledger[len(checks) : -1], strict=True):
        r = read(EVIDENCE / f"n{a['end']}.json")
        c = read(EVIDENCE / (b["label"] + "-check.json"))
        yield {
            "end_us": a["end"] / 1000,
            "probe": b["label"],
            "place_s": a["end_s"] - a["start_s"],
            "validate_s": b["end_s"] - b["start_s"],
            "max_mWb": 1000 * c["checks"]["flux_wb_turn"],
            "torque_W": c["checks"]["torque_equivalent_w"],
            "min_uH": c["checks"]["min_eigen_uh"],
            **dict(zip("ABCD", r["amps"], strict=True)),
        }


def forecast(t, grids):
    def warm(j):
        return np.array(
            [
                r["end_s"] - r["start_s"]
                for r in read(BASE / f"m01-r{j}/ledger.json")[1:]
            ]
        )

    pitch_count = 4 * (4 + 2 * 33)
    ledger = read(EVIDENCE / "ledger.json")
    launch = ledger[0]["start_s"]
    validation = sum(r["validate_s"] for r in t)
    placement = sum(r["place_s"] for r in t)
    retry = read(EVIDENCE / "status.json")["field_s"] - ledger[-1]["start_s"]
    replay = sum(r["runtime_s"] for r in grids)
    overhead = CHARGED - PRIOR - placement - validation - replay - retry - launch
    p = np.concatenate((warm(31), warm(37), warm(44), [r["place_s"] for r in t]))
    v = np.concatenate((warm(32), warm(39), [r["validate_s"] for r in t]))
    density = max(
        (len(warm(j)) + 1) / duration
        for j, duration in [(31, 550), (37, 550), (44, 1050)]
    )
    for scenario, freq, cost in [
        ("pilot", len(t) / 550, (placement + validation) / len(t)),
        ("loaded", density, p.mean() + v.mean()),
        ("stress", density, np.percentile(p, 90) + np.percentile(v, 90)),
    ]:
        pairs = math.ceil(pitch_count * PITCH * freq)
        blocks = math.ceil(pitch_count / 4)
        fields = pairs * cost
        # One full extra failed coarse replay per block. One extra replay of
        # the entire estimated sequence for convergence and model checks.
        run = pitch_count * PITCH / 550 * replay * 2
        fixed = blocks * (launch + overhead + retry)
        # Additional fields for worst excursions, mesh checks and local repair.
        reserve = 1000 * cost
        total = CHARGED + fields + run + fixed + reserve
        yield {
            "scenario": scenario,
            "charged_s": CHARGED,
            "mesh_start_s": launch,
            "placement_s": placement,
            "validation_s": validation,
            "replay_s": replay,
            "lost_attempt_s": retry,
            "other_s": overhead,
            "pitches": pitch_count,
            "field_pairs": pairs,
            "pair_s": cost,
            "fields_s": fields,
            "launch_and_retry_s": fixed,
            "two_replays_s": run,
            "reserve_s": reserve,
            "total_s": total,
            "margin_s": CEILING - total,
        }


def clock_risk(n):
    # Exact encoder masks at the scheduled sampling clock. No assumed currents.
    for offset in range(0, PERIOD, PERIOD // 4):
        starts = (4 + np.arange(3) * n) * PITCH * 1000
        samples = np.arange((PERIOD // 2 - offset) % PERIOD, starts[-1], PERIOD)
        enabled = mask(samples)
        counts = []
        bins = []
        for j in range(2):
            keep = (samples >= starts[j]) & (samples < starts[j + 1])
            counts.append(enabled[keep].sum(axis=0))
            phase = ((4 + j * n + np.arange(n)) * PITCH * 1000 + offset) % PERIOD
            bins.append(len(np.unique(np.floor(phase * 20 / PERIOD))))
        delta = counts[1] - counts[0]
        phase = (n * PITCH * 1000 / PERIOD) % 1
        yield {
            "pitches_per_window": n,
            "offset": offset / PERIOD,
            "first_bins": bins[0],
            "second_bins": bins[1],
            "phase_slip_us": min(phase, 1 - phase) * PERIOD / 1000,
            **dict(zip("ABCD", delta, strict=True)),
            "net_change_enabled_samples": sum(delta),
        }


def windows(costs):
    repair = read(BASE / "m01-r33/receipt.json")["seconds"] + sum(
        read(BASE / f"m01-r{j}/status.json")["field_s"] for j in [34, 35]
    )
    for n in range(32, 43):
        elapsed = 4 * (4 + 2 * n) * PITCH
        # Credit both replayed prefixes. Give the unvalidated r44 placements
        # an optimistic credit as well, without crediting missing validation.
        new = elapsed - 1375 - 600
        for r in costs:
            freq = 69 / 550 if r["scenario"] == "pilot" else 152 / 1050
            count = math.ceil(freq * new)
            given = sum(
                d["end_s"] - d["start_s"] for d in read(BASE / "m01-r44/ledger.json")
            )
            replay = new / 550 * r["replay_s"] * 2
            launch = math.ceil(new / (4 * PITCH)) * (
                r["mesh_start_s"] + r["other_s"] + r["lost_attempt_s"]
            )
            subtotal = CHARGED + launch + replay - given
            total = subtotal + (count + 1000) * r["pair_s"]
            # Separate sensitivity only. Newer chord centers may reduce repair frequency.
            recurring = new / 1650 * repair
            yield {
                "window": n,
                "rates": r["scenario"],
                "new_pairs": count,
                "prior_placement_credit_s": given,
                "total_s": total,
                "margin_s": CEILING - total,
                "without_reserve_s": total - r["reserve_s"],
                "break_even_pair_s": (CEILING - subtotal) / (count + 1000),
                "historical_repair_s": recurring,
                "with_repairs_s": total + recurring,
            }


def budget_plot(rows):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    for key, color in zip(
        ("pilot", "loaded", "stress"), ("#297765", "#8a6619", "#9b3f2a"), strict=True
    ):
        group = [r for r in rows if r["rates"] == key]
        ax.plot(
            [r["window"] for r in group],
            [r["total_s"] / 3600 for r in group],
            marker=".",
            label=key,
            color=color,
        )
    ax.axhline(CEILING / 3600, color="black", ls="--", label="50 h ceiling")
    ax.set(
        xlabel="Pitches per window · two windows at each of four offsets",
        ylabel="Cumulative hours",
        title="Window length sensitivity · optimistic reuse, no extra local repairs",
    )
    ax.legend(ncol=4, fontsize=8)
    fig.savefig(EVIDENCE / "cost.png", dpi=140)
    plt.close(fig)


def main(private=False):
    import matplotlib.pyplot as plt

    recover()
    g = list(grid(private))
    t = list(timings())
    costs = list(forecast(t, g))
    write("grid.csv", g)
    write("checks.csv", t)
    write("forecast.csv", costs)
    cases = list(windows(costs))
    write("windows.csv", cases)
    write("clocks.csv", [r for n in range(32, 43) for r in clock_risk(n)])
    budget_plot(cases)
    fig, axs = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True, layout="constrained")
    x = [r["end_us"] for r in t]
    for p, color in zip(
        "ABCD", ["#bc4714", "#197355", "#804695", "#9b7615"], strict=True
    ):
        axs[0].plot(x, [r[p] for r in t], label=p, color=color)
    axs[0].legend(ncol=4)
    axs[0].set(
        title="Half-carrier startup · Field placements and independent checks",
        ylabel="Current (A)",
    )
    for k, lim, col in [("max_mWb", 1, "#197355"), ("torque_W", 250, "#bc4714")]:
        axs[1].scatter(
            x,
            [r[k] / lim for r in t],
            label="Linkage" if lim == 1 else "Torque",
            color=col,
            s=10,
        )
    axs[1].axhline(1, ls="--", color="black")
    axs[1].set(yscale="log", ylabel="Error / limit", xlabel="Placement endpoint (µs)")
    axs[1].legend(ncol=2)
    fig.savefig(EVIDENCE / "offset.png", dpi=140)
    plt.close(fig)
    print([(r["scenario"], round(r["total_s"])) for r in costs])


if __name__ == "__main__":
    main()
