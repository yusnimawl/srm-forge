"""Reconcile the public ledgers without any solver or magnetic approximation."""

import csv
from itertools import combinations, product
from pathlib import Path

import numpy as np

from ..r48.plan import BASE, read, require
from ..r49.report import save

DEST = BASE / "m01-r53"


def table(name, root=DEST):
    with (root / name).open() as f:
        return list(csv.DictReader(f))


def power():
    ideal = read(DEST / "ideal.json")
    field = ideal["adjusted_field_and_closed_loops_w"][0]
    a = ideal["paths"]["720"]
    for w in table("partition.csv"):
        if w["grid_ns"] != "50":
            continue
        n = int(w["window"])
        p = read(BASE / f"m01-r{48 + n}/window-{n}.json")["50"]["powers_w"]
        shaft = float(table("shaft.csv", BASE / "m01-r50")[n - 1]["adjusted_w"])
        parts = {
            "current_at_common_rail": a["on_rail_w"] - float(w["on_rail_w"]),
            "return_inside_pulse": float(w["on_return_penalty_w"]),
            "chop_inside_pulse": float(w["on_chop_penalty_w"]),
            "drops_inside_pulse": float(w["on_drops_w"]),
            "ideal_curtailment": -a["on_curtailment_w"],
            "outside_pulse": a["outside_w"] - float(w["outside_w"]),
            "resistive_difference": p["copper"] - a["resistance_w"],
            "stored_change": p["stored_change"],
            "field_vs_loop": field + ideal["debit_w"] - a["loop_w"],
            "switched_closure": p["terminal"]
            - p["copper"]
            - p["stored_change"]
            - p["converted_torque"],
            "shaft_debit_difference": p["converted_torque"] - shaft - ideal["debit_w"],
        }
        require(
            abs(sum(parts.values()) - (field - shaft)) < 1e-6, "shaft reconciliation"
        )
        yield {"window": n, **parts, "total_gap_w": field - shaft}


def interactions(rows):
    labels = ("delay", "single", "lead", "physical")
    for track in ["observed", "ideal720"]:
        index = {
            r["case"]: r for r in rows if r["track"] == track and r["grid_ns"] == "50"
        }
        for a, b in combinations(range(4), 2):
            rest = [k for k in range(4) if k not in (a, b)]
            for settings in product("01", repeat=2):
                base = ["0"] * 4
                for k, v in zip(rest, settings, strict=True):
                    base[k] = v

                def delta(key, a=a, b=b, base=base, index=index):
                    v = []
                    for x, y in product("01", repeat=2):
                        case = base.copy()
                        case[a] = x
                        case[b] = y
                        v.append(float(index["factor_" + "".join(case)][key]))
                    return v[3] - v[2] - v[1] + v[0]

                yield {
                    "track": track,
                    "first": labels[a],
                    "second": labels[b],
                    "others": ",".join(f"{labels[k]}={base[k]}" for k in rest),
                    "shortfall_interaction_mwb": delta("shortfall_mwb"),
                    "work_interaction_w": delta("prescribed_on_w"),
                }


def forecast():
    bench = table("profile.csv")
    old = BASE / "m01-r50"
    blocks = table("blocks.csv", old)
    charge = read(DEST / "cost.json")
    spent = charge["prior_s"] + sum(r["seconds"] for r in charge["receipts"])

    def total(k):
        return sum(float(x[k]) for x in blocks)

    def ratio(kind):
        times = [
            sum(
                float(x["wall_s"])
                for x in bench
                if x["kind"] == kind and x["mode"] == m
            )
            for m in ["baseline", "combined"]
        ]
        return times[1] / times[0]

    run = sum(float(r["wall_s"]) for r in table("attempts.csv", old))
    speed = (
        (total("placement_s") + total("mid_s")) * (1 - ratio("placement"))
        + total("validation_s") * (1 - ratio("validation"))
    ) / run
    for x in table("forecast.csv", old):
        future = float(x["cumulative_s"]) - float(x["spent_s"])
        reserve = float(x["reserve_s"])
        for mode, cut in [
            ("unchanged", 0.0),
            ("half_transfer", speed / 2),
            ("projected", speed),
        ]:
            # Leave the entire old repair and replay reserve unchanged.
            amount = spent + future - cut * (future - reserve)
            yield {
                "pitches": int(x["pitches_per_window"]),
                "pace": x["scenario"],
                "mode": mode,
                "pace_reduction": cut,
                "charged_s": spent,
                "reserve_s": reserve,
                "cumulative_s": amount,
                "remaining_s": 180000 - amount,
            }


def replay_public(name):
    """Reproduce a single candidate using only the published ideal current trace."""
    import tempfile

    from .analyze import ENDS, START, repeat_ideal, screen
    from .control import cases, compile_bridge

    rows = table("ideal-current.csv")
    a = np.array([[float(r[p]) for p in "ABCD"] for r in rows])
    i = repeat_ideal({"amps_720": a}, 720, np.arange(START, ENDS[-1], 50))
    ideal = read(DEST / "ideal.json")["paths"]["720"]
    with tempfile.TemporaryDirectory() as folder:
        return screen(
            compile_bridge(Path(folder)),
            name,
            dict(cases())[name],
            "ideal720",
            i,
            50,
            ideal,
            None,
        )


def plot(parts, rows, costs):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(13, 8), layout="constrained")
    fig.suptitle(
        "M01   /   H-7.0 at 295 V and 18,961.8 rpm     •     What changed?",
        weight="bold",
    )
    a, b, c, d = axes.flat
    green, red, grey, orange = "#117052", "#a33936", "#4b4746", "#b66c0a"
    labels = [
        "Current at +295 V",
        "Return during pulse",
        "Freewheel and drops",
        "Ideal curtailment",
        "Outside pulse",
        "Heat, storage, other",
    ]
    keys = list(parts[0])[1:-1]
    z = [np.mean([p[k] for p in parts]) / 1000 for k in keys]
    x = [z[0], z[1], z[2] + z[3], z[4], z[5], sum(z[6:])]
    a.barh(labels, x, color=[red if v > 0 else green for v in x])
    a.axvline(0, color=grey, lw=0.7)
    a.invert_yaxis()
    a.set(
        title="Accounting for the 25.37 kW shaft gap",
        xlabel="Signed difference (kW), two-window mean",
    )
    lag = table("timing.csv", BASE / "m01-r51")
    for k, label, color in [
        ("request", "Request", grey),
        ("applied", "Applied duty", red),
    ]:
        b.hist(
            [float(r[k + "_lag_mech_deg"]) for r in lag],
            bins=np.arange(0, 12.1, 0.5),
            color=color,
            label=label,
            alpha=0.85,
        )
    b.set_ylim(0, 62)
    b.legend(frameon=False, loc="upper center", ncols=2)
    b.set(
        title="512 matched transitions",
        xlabel="Delay from ideal edge (mechanical degrees)",
        ylabel="Count",
    )
    index = {
        r["case"]: r for r in rows if r["track"] == "ideal720" and r["grid_ns"] == "50"
    }
    names = [
        "frozen",
        "pwm_100000",
        "sync_100000",
        "predict",
        "predict_single",
        "compare_clamp",
        "counted_single",
    ]
    c.barh(
        [
            "Frozen PI",
            "PWM only, 100 kHz",
            "All clocks, 100 kHz",
            "Predictive PI",
            "Predictive pulse",
            "Encoder + clamp",
            "Encoder, no clamp",
        ],
        [float(index[k]["mean_abs_mwb"]) for k in names],
        color=[red, grey, grey, orange, orange, green, grey],
    )
    c.invert_yaxis()
    c.set(
        title="Voltage error on prescribed ideal current",
        xlabel="Mean absolute pulse integral error (mWb·turn)",
    )
    for mode, label, color in [
        ("unchanged", "Original", grey),
        ("half_transfer", "Half saving", orange),
        ("projected", "Projected", green),
    ]:
        r = [
            x
            for x in costs
            if x["mode"] == mode and x["pace"] == "slowest_block" and x["pitches"] <= 48
        ]
        d.plot(
            [x["pitches"] for x in r],
            [x["cumulative_s"] / 3600 for x in r],
            ".-",
            label=label,
            color=color,
        )
    d.axhline(50, ls="--", color=red)
    d.legend(frameon=False, fontsize=9)
    d.set(
        title="Four-offset forecast at slower pace",
        xlabel="Pitches per window",
        ylabel="Cumulative hours",
    )
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=9)
        ax.grid(axis="x", alpha=0.16)
        ax.set_axisbelow(True)
    fig.savefig(DEST / "diagnosis.png", dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    parts = list(power())
    costs = list(forecast())
    rows = table("screen.csv")
    save(DEST / "gap.csv", parts)
    save(DEST / "forecast.csv", costs)
    save(DEST / "interactions.csv", list(interactions(rows)))
    plot(parts, rows, costs)
