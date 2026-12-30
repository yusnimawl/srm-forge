"""Recompute the decision, margins and offline encoder timing from public tables."""

import csv
from math import ceil

import numpy as np

from ..r49.report import save
from .check import CASE, OUT, compare, persist, read, require, within


def table(root, name):
    with (root / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


def timing(root):
    # Precompute an absolute phase schedule on the preceding 1024-count edge.
    # This is a best-case timer thought experiment with zero input jitter.
    count_ns = 60e9 / CASE.rpm / 4096
    require(1e9 / (4 * count_ns) < 400000 < 1e9 / count_ns, "emulator rate")
    result = []
    edges = table(root, "edges")
    for dt in (50, 100):
        for phase in "ABCD":
            rows = [r for r in edges if int(r["step"]) == dt and r["phase"] == phase]
            commands = [r for r in rows if r["signal"] == "duty"]
            gates = [r for r in rows if r["signal"] == "gates"]
            require(len(commands) == len(gates) == 144, "edge count")
            for r, g in zip(commands, gates, strict=True):
                t = int(r["left_ns"])
                count = round(t / count_ns)
                ideal = count * count_ns
                require(0 <= t - ideal < dt + 1e-5, "encoder")

                def enabled(c, phase=phase):
                    theta = ((6 * c - 1024 * "ABCD".index(phase)) % 4096) * 60 / 4096
                    return CASE.on <= theta < CASE.off

                on = float(r["value"]) == 1
                require(
                    enabled(count) == on
                    and enabled(count - 1) != on
                    and int(g["value"]) == (3 if on else 0)
                    and int(g["left_ns"]) - t == (600 if on else 200),
                    "gate",
                )
                anchor = (count // 4 - 1) * 4
                projected = (
                    anchor * count_ns + round((count - anchor) * count_ns / 10) * 10
                )
                result.append(
                    {
                        "dt": dt,
                        "phase": phase,
                        "on": int(on),
                        "ideal_ns": ideal,
                        "late_ns": t - ideal,
                        "next_1024_ns": (ceil(count / 4) * 4 - count) * count_ns,
                        "projected_error_ns": projected - ideal,
                        "lead_ns": ideal - anchor * count_ns,
                    }
                )
    return result


def decision(root):
    w = read(root / "settled.json")["windows"]
    refinement = read(root / "refinement.json")
    for a, b in [
        *[
            (r["fine"], r["coarse"])
            for r in [*w, refinement["refined"], refinement["baseline"]]
        ],
        *[
            (r[k], s[k])
            for r, s in [(w[0], w[1]), (refinement["refined"], refinement["baseline"])]
            for k in ("fine", "coarse")
        ],
    ]:
        require(within(compare(a, b)), "convergence")
        for x in (a, b):
            require(
                all(x["checks"].values())
                and abs(x["closure_w"]["total"]) <= 5
                and x["gates"]["max_delay_ns"] <= 100
                and max(x["phase"]["peak_a"]) <= 170
                and max(x["phase"]["rms_a"]) <= 20 * 6.021984195992642
                and all(max(x["devices"][k]["rms_a"]) <= 100 for k in "UL"),
                "window",
            )
    power = table(root, "power")
    require(len(power) == 4 and all(int(r["bins"]) == 20 for r in power), "bins")
    ledger = table(root, "ledger")
    nominal = []
    for j, window in zip([99, 135], w, strict=True):
        for k, dt in (("fine", 50), ("coarse", 100)):
            p = window[k]["powers_w"]
            for samples in (64, 128):
                (r,) = [
                    q
                    for q in ledger
                    if (int(q["through"]), int(q["step"]), int(q["samples"]))
                    == (j, dt, samples)
                ]
                watts = p["converted_torque"] - sum(
                    float(r[u]) for u in ("iron_w", "laser_w", "drag_w")
                )
                require(
                    abs(p["converted_torque"] - float(r["converted_w"])) < 1e-6
                    and abs(watts - float(r["adjusted_w"])) < 1e-6
                    and abs(p["converted_torque"] - p["converted_flux"]) < 5,
                    "ledger",
                )
                nominal.append(watts)
    last = w[-1]["fine"]
    timing_rows = timing(root)
    (final,) = [
        r
        for r in ledger
        if (r["through"], r["step"], r["samples"]) == ("135", "50", "128")
    ]
    conversion = last["powers_w"]["converted_torque"]
    low = min(nominal)
    return {
        "minimum_observed_adjusted_w": low,
        "maximum_observed_adjusted_w": max(nominal),
        "minimum_observed_margin_w": low - 30000,
        "margin_fraction_of_conversion": (low - 30000)
        / min(float(q["converted_w"]) for q in ledger),
        "observed_simulation_above_minimum": low > 30000,
        "conservative_physical_lower_bound_w": None,
        "physical_verdict": "unresolved",
        "nominal_final_w": conversion
        - sum(float(final[k]) for k in ("iron_w", "laser_w", "drag_w")),
        "iron_and_cut_break_even_factor": (conversion - float(final["drag_w"]) - 30000)
        / (float(final["iron_w"]) + float(final["laser_w"])),
        "ripple_fraction": (last["torque"]["max_nm"] - last["torque"]["min_nm"])
        / last["torque"]["mean_nm"],
        "encoder": {
            "count": len(timing_rows),
            "late_1024_max_ns": max(r["next_1024_ns"] for r in timing_rows),
            "missed_100ns_1024": sum(r["next_1024_ns"] > 100 for r in timing_rows),
            "timer_error_max_ns": max(
                abs(r["projected_error_ns"]) for r in timing_rows
            ),
            "min_lead_ns": min(r["lead_ns"] for r in timing_rows),
        },
        "high_field_fraction_of_iron_loss": np.average(
            [
                float(r["high_share"])
                for r in table(root, "iron")
                if r["through"] == "135" and r["samples"] == "128"
            ],
            weights=[
                float(r["iron_w"])
                for r in table(root, "iron")
                if r["through"] == "135" and r["samples"] == "128"
            ],
        ),
    }


if __name__ == "__main__":
    save(OUT / "encoder.csv", timing(OUT))
    record = decision(OUT)
    persist(OUT / "verdict.json", record)
    print(record)
