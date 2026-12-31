"""Make flat engineering tables. Keep independent-phase and coupled evidence apart."""

import csv
import math
from dataclasses import replace

import numpy as np

from .gears import RAT, SETS, Road, describe, options, table
from .models import BUSES, OUT, SPEEDS, read, save
from .screen import path


def csvfile(name, rows):
    if not rows:
        return
    f = OUT / (name + ".csv")
    with f.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)


def runs(rows, threshold):
    intervals = []
    active = None
    for r in rows:
        if r.get("shaft_w", -math.inf) > threshold:
            if active is None:
                active = [r["rpm"], r["rpm"], 1]
                intervals.append(active)
            else:
                active[1] = r["rpm"]
                active[2] += 1
        else:
            active = None
    return intervals


def metrics(rows):
    ok = [r for r in rows if "shaft_w" in r]
    if not ok:
        return {"error": "no samples"}
    peak = max(ok, key=lambda r: r["shaft_w"])
    torque = max(ok, key=lambda r: r["shaft_nm"])
    knee = next(
        (r["rpm"] for r in ok if r["rpm"] > torque["rpm"] and r["shaft_nm"] < 0.95 * torque["shaft_nm"]), None
    )
    r30, r32 = runs(rows, 30000), runs(rows, 32000)
    first = lambda rs: next((a for a, b, n in rs if n > 1), None)
    return {
        "peak_w": peak["shaft_w"],
        "rpm_peak": peak["rpm"],
        "peak_nm": torque["shaft_nm"],
        "rpm_torque": torque["rpm"],
        "knee95": knee,
        "first30": first(r30),
        "first32": first(r32),
        "intervals30": r30,
        "intervals32": r32,
    }


def fixed(data, rats, road):
    tab = table(data, road)
    n = len(rats)
    candidates = np.flatnonzero((RAT[SETS[n]] == rats).all(axis=1))
    idx = candidates.item()
    score, s = options(tab, n)
    if not math.isfinite(score[idx]):
        return None
    return describe(data, tab, rats, [int(x[idx]) for x in s], road)


def breakeven(data, rats, target, field, limit):
    lo, hi = 0.0, limit
    base = Road()
    for _ in range(15):
        d = (lo + hi) / 2
        value = getattr(base, field) + (-d if field == "eta" else d)
        # Only evaluate the fixed ratio set. Reoptimize shifts as losses change.
        tab = table(data, replace(base, **{field: value}))
        i = [int(x - RAT[0]) for x in rats]
        times = tab[2][i[0], i[1]]
        if len(i) == 3:
            times = np.minimum.accumulate(times[:-3]) + tab[2][i[1], i[2], 3:]
        cost = tab[1][i[-1]] - tab[0][i[0]] + times.min()
        if cost <= target:
            lo = d
        else:
            hi = d
    return lo


def sensitivity(m, data, rows):
    road = Road()
    shifts = []
    for b, curve in data.items():
        cases = [x for x in rows if x["bus"] == b and x["id"] == m["id"] and x["method"] == "all"]
        for i, row in enumerate(cases):
            ratios = row["ratios"]
            penalties = {}
            if i and cases[i - 1]["t50_150"] and row["t50_150"] and row["t50_150"] <= cases[i - 1]["t50_150"]:
                for field, limit in [("mass", 100), ("eta", 0.25), ("shift", 2.0)]:
                    penalties["extra_" + field] = breakeven(
                        curve, ratios, cases[i - 1]["t50_150"], field, limit
                    )
            shifts.append(dict(row, label="nominal", **penalties))
            for field, value in [
                ("mass", 305),
                ("mass", 310),
                ("eta", 0.91),
                ("eta", 0.88),
                ("cda", 0.45),
                ("cda", 0.65),
                ("shift", 0.1),
                ("shift", 0.5),
            ]:
                result = fixed(curve, ratios, replace(road, **{field: value}))
                shifts.append(
                    {"id": m["id"], "bus": b, "ratios": ratios, "label": f"{field}={value}"}
                    | (result or {"t50_150": None})
                )
    return shifts


def flatten(rows):
    return [
        {k: v for k, v in r.items() if k != "changes"}
        | {f"shift{i + 1}_{k}": v for i, c in enumerate(r.get("changes", [])) for k, v in c.items()}
        for r in rows
    ]


def run():
    gears = read(OUT / "gearbox.json")
    csvfile("vehicles", flatten(gears))
    motors = [m for m in read(OUT / "motors.json") if "id" in m]
    csvfile("hardware", motors)
    summary = []
    samples = []
    failures = []
    sens = []
    for m in motors:
        curves = {b: read(path(m, b)) for b in BUSES}
        if m["id"] in ("H-7.0", "F-7.0"):
            sens.extend(sensitivity(m, curves, gears))
        for b, rows in curves.items():
            summary.append(dict(id=m["id"], kg=m["kg"], bus=b, **metrics(rows)))
            if not set(SPEEDS) <= {r["rpm"] for r in rows}:
                raise ValueError("missing grid points")
            for r in rows:
                flat = {k: v for k, v in r.items() if k not in ["controls", "best", "counts", "cache"]}
                if "error" in r:
                    failures.append(flat)
                samples.append(flat | r.get("best", {}))
    csvfile("sensitivity", flatten(sens))
    csvfile("summary", summary)
    csvfile("samples", samples)
    shared = sorted(set(SPEEDS))
    leaders = []
    for b in BUSES:
        for rpm in shared:
            points = [r for r in samples if r["rpm"] == rpm and r["bus"] == b and "shaft_w" in r]
            for cap in (7, 10):
                sub = [r for r in points if r["kg"] <= cap]
                if sub:
                    best = max(sub, key=lambda r: r["shaft_w"])
                    leaders.append(
                        {"bus": b, "kg_cap": cap, "rpm": rpm, "id": best["id"], "shaft_w": best["shaft_w"]}
                    )
    csvfile("leaders", leaders)
    coupled = [read(f) for f in sorted((OUT / "coupled").glob("*/result.json"))]
    checked = {
        (r["id"], r["bus"], r["rpm"]) for r in coupled if r.get("valid") and r.get("spread_w", 1000) <= 50
    }
    missing = [
        {"id": r["id"], "rpm": r["rpm"], "bus": r["bus"]}
        for r in samples
        if (r["id"], r["bus"], r["rpm"]) not in checked
    ]
    csvfile("without_coupled_check", missing)
    save(
        OUT / "coverage.json",
        {
            "screen_count": len(samples),
            "failed": failures,
            "summary": summary,
            "coupled": coupled,
            "missing": len(missing),
        },
    )
    csvfile(
        "coupled",
        [
            {
                "id": r["id"],
                "bus": r["bus"],
                "rpm": r["rpm"],
                "gate": r["gate"],
                "field_shaft_w": r.get("shaft_w", [None] * 3)[0],
                "loop360_shaft_w": r.get("shaft_w", [None] * 3)[1],
                "loop720_shaft_w": r.get("shaft_w", [None] * 3)[2],
                "count": r.get("count"),
                "stretch": r.get("stretch"),
                "shaft_nm": r.get("shaft_nm"),
                "passes": r.get("passes"),
                "cache": r.get("cache"),
                "seconds": r.get("seconds_loss", 0) + r["seconds_field"],
                "map_em_w": r.get("map_w"),
                "field_em_w": r.get("field_w"),
                "model_input_w": r.get("input_w"),
                "ideal_average_dc_link_a": r.get("input_w", 0) / r["bus"] if r.get("input_w") else None,
                "max_phase_rms_a": max(r["steps720"]["rms_a"]) if "steps720" in r else None,
                "switch_rms_a": "unresolved",
                "pack_current_a": "unresolved",
                "rail_fraction": r.get("steps720", {}).get("rail_fraction"),
                "clamped_fraction": r.get("steps720", {}).get("clamped_fraction"),
                "maximum_phase_v": r.get("steps720", {}).get("max_applied_v"),
                "control_on_deg": r["control"]["on_deg"],
                "control_off_deg": r["control"]["off_deg"],
                "phase_cap_a": r["control"]["cap_a"],
                "beyond_iron_fit": r.get("beyond_fit"),
                "worst_cut_shaft_w": min(r["shaft_w"]) - r["iron_w"] * max(r["cut_edge_rel"])
                if r.get("shaft_w")
                else None,
                "spread": r.get("spread_w"),
                "kg": r["kg"],
                "valid": r["valid"],
                "peak_device_a": r.get("steps720", {}).get("device_a"),
                "rms_a_per_mm2": r.get("steps720", {}).get("max_j_a_mm2"),
                "iron": r.get("iron_w"),
                "drag": r.get("mechanical_w"),
                "dc": r.get("steps720", {}).get("dc_w"),
                "error": r.get("error"),
            }
            for r in coupled
        ],
    )
    print(len(samples), len(failures), len(coupled), len(missing))


if __name__ == "__main__":
    run()
