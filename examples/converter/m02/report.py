"""Reduce the archived receiving run to replayable numerical evidence."""

import csv
import os
from pathlib import Path

import numpy as np

from ..r49.report import save
from . import drive as d
from .check import convergence
from .guard import run_guarded
from .plan import CACHE, OMEGA, OUT, PITCH, RPM, persist, read, require


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def devices(i, g):
    return {
        "U": i * (g == 3),
        "L": i * (g != 0),
        "D1": i * (g != 3),
        "D2": i * (g == 0),
    }


def wave(session, t):
    grid = t["ns"]
    s = slice(np.searchsorted(grid, 209 * PITCH, side="right"), None)
    i = t["amps"][s]
    g = t["gates"][s]
    dc = ((g == 3).astype(float) - (g == 0)) * i
    data = {
        "ns": grid[s],
        "nm": t["nm"][s],
        "link_a": dc.sum(axis=1),
        "stored_j": t["stored_j"][s],
    }
    for name, x in {
        "phase": i,
        "v": t["voltage"][s],
        "gate": g,
        "flux": t["flux"][s],
        **devices(i, g),
    }.items():
        for p, c in enumerate("ABCD"):
            data[f"{c}_{name}"] = x[:, p]
    np.savetxt(
        session / "pitch.csv",
        np.column_stack(list(data.values())),
        fmt="%.11g",
        delimiter=",",
        header=",".join(data),
        comments="",
    )


def rails(t, a, b, dt):
    # Integrate commanded rail time separately from actual nonzero conduction.
    n = t["ns"]
    s = slice(np.searchsorted(n, a, side="right"), np.searchsorted(n, b) + 1)
    time = np.minimum(n[s], b) - np.maximum(n[s] - dt, a)
    require(abs(time.sum() - (b - a)) < 1e-4, "rail coverage")
    for j, c in enumerate("ABCD"):
        g = t["gates"][s, j]
        off = (t["amps"][s, j] == 0) & (t["prior_amps"][s, j] == 0)
        yield {
            "phase": c,
            "positive": time[g == 3].sum() / time.sum(),
            "freewheel": time[g == 1].sum() / time.sum(),
            "return_command": time[g == 0].sum() / time.sum(),
            "return_conducting": time[(g == 0) & ~off].sum() / time.sum(),
            "zero_current": time[off].sum() / time.sum(),
        }


def field_rows():
    for q in read(OUT / "freeze.json"):
        x = read(CACHE / "check-21" / (q["label"] + "-check.json"))
        require(
            x["prediction_sha256"] == q["sha256"] == d.digest(q["prediction"])
            and x["verdict"] == "pass"
            and not x["miss"],
            "independent check",
        )
        yield {
            "id": q["label"],
            "step": q["dt"],
            "through": q["through"],
            "ns": q["ns"],
            "selection": " / ".join(q["selection"]),
            **x["checks"],
            "delta_nm": x["delta_nm"],
            "delta_j": x["delta_j"],
            "verdict": x["verdict"],
        }


def eligible(watts, mass, rpm, peak, rms, density):
    return bool(
        watts > 30000
        and 0 < mass <= 7
        and 0 < rpm < 20000
        and 0 < peak <= 170
        and 0 < rms <= 100
        and 0 < density <= 20
    )


def summarize(session):
    d.verify()
    ref = read(OUT / "reference.json")
    w = read(OUT / "settled.json")["windows"]
    tests = convergence(w)
    fine = read(OUT / "refinement.json")
    tests += convergence([fine["baseline"], fine["refined"]])
    fields = list(field_rows())
    save(session / "extrema.csv", fields)
    bridge = read(OUT / "bridge.json")
    for r in [*bridge, *fine["bridge"]]:
        require(
            r["max_support_a"] <= 1.27
            and r["worst_ns"] <= 100.00001
            and [z["offset_ns"] for z in r["offsets"]] == [0, 12500, 25000, 37500]
            and all(z["unequal"] == z["max_voltage_delta"] == 0 for z in r["offsets"]),
            "bridge",
        )
    controls = []
    for dt in d.STEPS:
        t = d.history(210, dt)
        if dt == 50:
            wave(session, t)
        for j in (150, 210):
            controls.extend(
                {"step": dt, "through": j, **r}
                for r in rails(t, (j - 60) * PITCH, j * PITCH, dt)
            )
        del t
    save(session / "rails.csv", controls)
    data = rows(OUT / "ledger.csv")
    power = []
    current = []
    for through, window in zip((150, 210), w, strict=True):
        for key, dt in [("coarse", 100), ("fine", 50)]:
            z = window[key]
            p = z["powers_w"]
            for rate in (64, 128):
                (q,) = [
                    r
                    for r in data
                    if (int(r["through"]), int(r["step"]), int(r["samples"]))
                    == (through, dt, rate)
                ]
                adjusted = p["converted_torque"] - sum(
                    float(q[k]) for k in ("iron_w", "laser_w", "drag_w")
                )
                require(
                    abs(adjusted - float(q["adjusted_w"])) < 1e-7
                    and abs(float(q["drag_w"]) - ref["drag_w"]) < 1e-8,
                    "ledger",
                )
                power.append(adjusted)
            for name, x in {"phase": z["phase"], **z["devices"]}.items():
                for j, c in enumerate("ABCD"):
                    current.append(
                        {
                            "through": through,
                            "step": dt,
                            "phase": c,
                            "path": name,
                            "peak_a": x["peak_a"][j],
                            "rms_a": x["rms_a"][j],
                            "loss_w": x["loss_w"][j]
                            if name != "phase"
                            else x["rms_a"][j] ** 2 * ref["motor"]["resistance"],
                        }
                    )
    save(session / "currents.csv", current)
    require(len(data) == 8 and np.ptp(power) <= 50, "adjusted power span")
    amps = max(max(r["peak_a"]) for r in bridge)
    rms = max(x["rms_a"] for x in current if x["path"] in ("U", "L"))
    density = max(x["rms_a"] for x in current if x["path"] == "phase") / (
        ref["motor"]["area_mm2"] * ref["motor"]["paths"]
    )
    low = min(power)
    final = power[-1]
    require(max(z["peak_a"] for z in current) <= amps + 1e-7, "history")
    result = {
        "conditional_pass": eligible(low, ref["motor"]["kg"], RPM, amps, rms, density),
        "physical_acceptance": "open",
        "minimum_w": low,
        "margin_w": low - 30000,
        "maximum_w": max(power),
        "last_w": final,
        "last_nm": final / OMEGA,
        "last_w_kg": final / ref["motor"]["kg"],
        "difference_to_reference_w": dict(
            zip(
                ref["ordered_estimates"],
                final - np.array(ref["shaft_adjusted_w"]),
                strict=True,
            )
        ),
        "history_peak_a": amps,
        "max_switch_rms_a": rms,
        "phase_density_a_mm2": density,
        "tests": tests,
        "independent_checks": len(fields),
        "worst_flux_wb_turn": max(x["flux_wb_turn"] for x in fields),
        "worst_torque_equiv_w": max(x["torque_equivalent_w"] for x in fields),
        "min_eigen_uh": min(x["min_eigen_uh"] for x in fields),
    }
    persist(session / "decision.json", result)
    trend = []
    for k in range(1, 19):
        path = CACHE / f"drive-{k:02}" / "windows.json"
        if path.exists():
            for r in read(path):
                f = r["fine"]
                trend.append(
                    {
                        "pitch": r["pitch"],
                        "conversion_w": f["powers_w"]["converted_torque"],
                        "peak_a": max(f["phase"]["peak_a"]),
                        "max_switch_rms_a": max(
                            max(f["devices"][key]["rms_a"]) for key in "UL"
                        ),
                        "balance_w": f["closure_w"]["total"],
                        **{
                            f"grid_{key}": value
                            for key, value in r["difference"].items()
                        },
                    }
                )
    require([r["pitch"] for r in trend] == list(range(2, 211, 2)), "coverage")
    save(session / "trend.csv", trend)
    print(final, low, rms, density, flush=True)


def work(session):
    with d.speed():
        summarize(session)


if __name__ == "__main__":
    a = read(Path(os.environ["M02_HOLD"]))
    require(a["label"].startswith("report-") and not a["args"], "report")
    run_guarded(a["label"], a["budget"], work)
