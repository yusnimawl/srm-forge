"""Rebuild the zero-offset decision and four-offset planning scenarios offline."""

import csv
import itertools
import math

import numpy as np

from ..r48.plan import BASE, ENDS, MANDATE, PITCH, PRIOR, read, require
from ..r49.report import save, summaries
from .iron import DEST


def table(name):
    with (DEST / name).open() as f:
        return list(csv.DictReader(f))


def compare(name, x, y):
    for part in ["phase", "U", "L", "D1", "D2"]:
        a, b = [v[part] if part == "phase" else v["devices"][part] for v in (x, y)]
        row = {"comparison": name, "part": part}
        for key, limit in [("peak_a", 1), ("rms_a", 0.5)]:
            d = abs(np.subtract(a[key], b[key]))
            row.update(
                {
                    key: max(d),
                    key + "_phase": "ABCD"[d.argmax()],
                    key + "_pass": max(d) <= limit,
                }
            )
        row["power_difference_w"] = abs(
            x["powers_w"]["converted_torque"] - y["powers_w"]["converted_torque"]
        )
        row["pass"] = (
            row["power_difference_w"] <= 50 and row["peak_a_pass"] and row["rms_a_pass"]
        )
        yield row


def ledger(data):
    drag = read(DEST / "sampling.json")["drag_w"]
    area = read(BASE / "m01/manifest.json")["winding"]
    pitches = table("pitches.csv")
    samples = table("feedback.csv")
    require(
        [int(s["ns"]) for s in samples] == list(range(1375000, ENDS[-1], 50000)), "ADC"
    )
    require(
        all(
            x["request_" + p] == y["duty_" + p]
            for x, y in itertools.pairwise(samples)
            for p in "ABCD"
        ),
        "latch",
    )
    for j, window in enumerate(data):
        r = window["50"]
        p = r["powers_w"]
        iron = [
            x
            for x in table("iron.csv")
            if int(x["window"]) == j + 1 and int(x["samples_per_pitch"]) == 128
        ]
        require(len(iron) == 4, "iron")
        loss = sum(float(x["iron_w"]) for x in iron)
        cut = sum(float(x["laser_delta_w"]) for x in iron)
        shaft = p["converted_torque"] - drag - loss
        rows = pitches[32 * j : 32 * j + 32]

        def mean(key, rows=rows):
            return np.mean([float(x[key]) for x in rows])

        avg = mean("link_a")
        require(
            abs(avg * 295 - p["net_input"]) < 1e-6
            and abs(mean("converted_w") - p["converted_torque"]) < 1e-6,
            "independent pitch sum",
        )
        require(
            len({x["carrier_bin"] for x in rows}) == 20 and all(r["checks"].values()),
            "window",
        )
        requests = [
            float(x["request_" + ph])
            for x in samples
            if r["start_ns"] <= int(x["ns"]) < r["end_ns"]
            for ph in "ABCD"
            if float(x["request_" + ph]) >= 0
        ]
        yield {
            "window": j + 1,
            "converted_w": p["converted_torque"],
            "iron_w": loss,
            "drag_w": drag,
            "nominal_w": shaft,
            "laser_delta_w": cut,
            "adjusted_w": shaft - cut,
            "link_mean_a": avg,
            "link_rms_a": math.sqrt(mean("link_square_a2")),
            "ac_link_rms_a": math.sqrt(mean("link_square_a2") - avg**2),
            "max_rms_a_mm2": max(r["phase"]["rms_a"])
            / (area["paths"] * area["area_mm2"]),
            "enabled": len(requests),
            "full_on": requests.count(1.0),
            "peak_to_peak_nm": r["torque"]["max_nm"] - r["torque"]["min_nm"],
        }


def forecast():
    rows = table("blocks.csv")
    attempts = table("attempts.csv")
    require([int(r["end_ns"]) for r in rows] == ENDS, "blocks")

    def total(key):
        return sum(float(r[key]) for r in rows)

    wall = sum(float(r["wall_s"]) for r in attempts)
    post = read(DEST / "diagnostic.json")["seconds"]
    require(wall + post <= MANDATE["additional_s"], "trial")
    spent = PRIOR + wall + post
    fields = total("placement_s") + total("mid_s") + total("validation_s")
    replay = total("replay_100_s") + total("replay_50_s")
    pair = total("placement_s") / total("placed") + total("validation_s") / total(
        "probes"
    )
    # Price missing field placements in the reused block. No credit for half-offset startup.
    elapsed = (ENDS[-1] - int(rows[0]["start_ns"])) / PITCH
    rate = (wall + 152 * total("placement_s") / total("placed")) / elapsed
    rates = [
        sum(
            float(r[k])
            for k in [
                "placement_s",
                "mid_s",
                "validation_s",
                "replay_100_s",
                "replay_50_s",
            ]
        )
        * PITCH
        / (int(r["end_ns"]) - int(r["start_ns"]))
        for r in rows[1:]
    ]
    overhead = (wall - fields - replay) / elapsed
    high = max(rate, max(rates) + overhead)
    print(
        "wall, fields, replay, other, mean pair, rate, high",
        wall,
        fields,
        replay,
        wall - fields - replay,
        pair,
        rate,
        high,
    )
    for n in [32, 33, 34, 36, 40, 42, 48, 64]:
        # Retain 68 completed pitches. Charge both extensions at all four offsets.
        pitches = 4 * (4 + 2 * n) - 68
        for scenario, pace in [("observed", rate), ("slowest_block", high)]:
            # As r47, allow 1000 extra independent pairs and two additional fine-grid sets.
            reserve = (
                (1000 * pair + 2 * replay / elapsed * 4 * (4 + 2 * n)) * pace / rate
            )
            cumulative = spent + pace * pitches + reserve
            yield {
                "pitches_per_window": n,
                "scenario": scenario,
                "spent_s": spent,
                "additional_pitches": pitches,
                "seconds_per_pitch": pace,
                "reserve_s": reserve,
                "cumulative_s": cumulative,
                "margin_s": 180000 - cumulative,
                "needed_saving_fraction": max(
                    0, (cumulative - 180000) / (cumulative - spent)
                ),
            }


def draw(data, costs, ledger_rows):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 2, figsize=(12, 7.7), layout="constrained")
    fig.suptitle(
        "H-7.0   /   Zero carrier offset     •     295 V     •     18,961.8 rpm     •     20 kHz",
        weight="bold",
    )
    maroon, green, grey = "#a33936", "#147455", "#4b4746"
    a, b, c, d = ax.flat
    rows = table("pitches.csv")
    for j, color in enumerate([green, maroon]):
        t = rows[32 * j : 32 * j + 32]
        a.plot(
            [float(x["pitch"]) for x in t],
            [float(x["converted_w"]) / 1000 for x in t],
            ".-",
            color=color,
            lw=1,
            label=f"Window {j + 1}   {ledger_rows[j]['converted_w'] / 1000:.3f} kW",
        )
    a.set(
        title="Converted power varies by pitch",
        xlabel="Pitch starting index",
        ylabel="kW",
    )
    a.legend(frameon=False, fontsize=9)
    rows = [
        r for r in table("waveform.csv") if 66 * PITCH <= float(r["ns"]) < 68 * PITCH
    ]
    for key, color in zip("ABCD", [maroon, green, grey, "#bb7801"], strict=True):
        b.plot(
            [float(r["ns"]) / PITCH for r in rows],
            [float(r[key]) for r in rows],
            label=key,
            color=color,
            lw=1.3,
        )
    b.axhline(125.29, ls=":", color=grey, label="Command")
    b.set(
        title="Phase currents in final two pitches",
        xlabel="Pitch",
        ylabel="A",
        ylim=(0, 134),
    )
    b.legend(
        ncols=3, frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, 0.94)
    )
    parts = list(compare("windows", data[0]["50"], data[1]["50"]))
    x = np.arange(len(parts))
    c.bar(x - 0.18, [v["peak_a"] for v in parts], 0.36, color=grey, label="Peak / 1 A")
    c.bar(
        x + 0.18,
        [v["rms_a"] / 0.5 for v in parts],
        0.36,
        color=green,
        label="RMS / 0.5 A",
    )
    c.axhline(1, ls="--", color=maroon)
    c.set_xticks(x, [v["part"] for v in parts])
    c.set(
        title="Largest change between windows by path", ylabel="Multiple of drift limit"
    )
    c.legend(frameon=False, fontsize=9)
    for mode, color, label in [
        ("observed", green, "Mean pace"),
        ("slowest_block", grey, "Slowest block"),
    ]:
        t = [
            r for r in costs if r["scenario"] == mode and r["pitches_per_window"] <= 48
        ]
        d.plot(
            [r["pitches_per_window"] for r in t],
            [r["cumulative_s"] / 3600 for r in t],
            ".-",
            label=label,
            color=color,
        )
    d.axhline(50, ls="--", color=maroon, label="50 h ceiling")
    d.set(
        title="Four-offset forecast including reserves",
        xlabel="Pitches per window",
        ylabel="Cumulative hours",
    )
    d.legend(frameon=False, fontsize=9)
    for pane in ax.flat:
        pane.spines[["top", "right"]].set_visible(False)
        pane.grid(axis="y", alpha=0.18)
        pane.set_axisbelow(True)
    fig.savefig(DEST / "trial.png", dpi=150)
    plt.close(fig)


def rebuild():
    data = [read(BASE / f"m01-r{49 + n}/window-{n + 1}.json") for n in range(2)]
    summaries(data, DEST)
    diffs = []
    for j, v in enumerate(data, 1):
        diffs.extend(compare(f"grid_window_{j}", v["100"], v["50"]))
    for step in ["100", "50"]:
        diffs.extend(compare("windows_" + step, data[0][step], data[1][step]))
    save(DEST / "drift.csv", diffs)
    lags = read(DEST / "lags.json")
    save(
        DEST / "lag-drift.csv",
        [r for lag in ["32", "33", "42"] for r in compare(lag, lags["0"], lags[lag])],
    )
    results = list(ledger(data))
    save(DEST / "shaft.csv", results)
    costs = list(forecast())
    save(DEST / "forecast.csv", costs)
    draw(data, costs, results)


if __name__ == "__main__":
    rebuild()
