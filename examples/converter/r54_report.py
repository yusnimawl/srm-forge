"""Read-only analysis of the r54 spinning start. No advancing field or drive state."""

import os
from pathlib import Path

import numpy as np

from .r48.plan import BASE, PITCH, PLAN, START, digest, persist, read, require, sha
from .r48.windows import measure
from .r49.report import save, stream
from .r53.analyze import CFG, OFF, ON
from .r54.guard import FOLDER as F
from .r54.pilot import ENDS, STOP

DEST = BASE / "m01-r54"
IDEAL = read(BASE / "m01-r53/ideal.json")["paths"]["720"]["on_vs_mwb"]


def pulses(v, dt):
    """One last complete original window per phase, plus the earlier C and D."""
    out = []
    for k in range(4):
        for pitch in range(5):
            a = (pitch + k / 4 + ON) * PITCH
            b = (pitch + k / 4 + OFF) * PITCH
            if not START <= a < b <= STOP:
                continue
            left = START + dt * np.arange(len(v))
            overlap = np.clip(np.minimum(left + dt, b) - np.maximum(a, left), 0, dt)
            require(abs(overlap.sum() - (b - a)) < 1e-6, "pulse coverage")
            voltage = overlap @ v[:, k] * 1e-6
            out.append(
                {
                    "phase": "ABCD"[k],
                    "pitch": pitch,
                    "on_ns": a,
                    "off_ns": b,
                    "on_mwb": voltage,
                    "ideal_mwb": IDEAL[k],
                    "deficit_mwb": IDEAL[k] - voltage,
                    "last": b + PITCH > STOP,
                }
            )
    return out


def summary(trace, dt):
    s = measure([trace], START, STOP)
    require(all(s["checks"].values()), "timing or energy")
    v = trace["voltage"][-((STOP - START) // dt) :]
    p = pulses(v, dt)
    d = np.array([q["deficit_mwb"] for q in p if q["last"]])
    require(len(d) == 4, "phase coverage")
    return (
        s,
        p,
        dict(
            **s["powers_w"],
            residual_w=s["closure_w"]["total"],
            phase_peak_a=max(s["phase"]["peak_a"]),
            phase_rms_a=max(s["phase"]["rms_a"]),
            density_a_mm2=max(s["phase"]["rms_a"])
            / (CFG["winding"]["paths"] * CFG["winding"]["area_mm2"]),
            peak_a=max(max(s["devices"][k]["peak_a"]) for k in "UL"),
            rms_a=max(max(s["devices"][k]["rms_a"]) for k in "UL"),
            signed_deficit_mwb=d.mean(),
            abs_deficit_mwb=abs(d).mean(),
            timing_ns=s["gates"]["max_delay_ns"],
        ),
    )


def fields():
    results = []
    for stop in ENDS:
        root = F / str(stop)
        for f in sorted(root.rglob("frozen.json")):
            for p in read(f):
                r = read(f.parent / (p["label"] + ".json"))
                c = read(f.parent / (p["label"] + "-check.json"))
                require(
                    digest(p) == r["id"]
                    and digest(r["data"]) == r["digest"]
                    and digest(p["prediction"])
                    == p["sha256"]
                    == c["prediction_sha256"],
                    "evidence",
                )
                results.append(
                    {
                        "block": stop,
                        "folder": str(f.parent.relative_to(F)),
                        "probe": p["label"],
                        "theta": p["theta"],
                        "verdict": c["verdict"],
                        "flux_wb_turn": c["checks"]["flux_wb_turn"],
                        "torque_w": c["checks"]["torque_equivalent_w"],
                        "min_uh": min(
                            c[k][s]
                            for k in ["fe", "model"]
                            for s in ["min_uh", "active_uh"]
                        ),
                        "seconds": r["elapsed_s"],
                        "prediction": p["sha256"],
                        "direct": r["digest"],
                    }
                )
    return results


def compare(s, t):
    stats = {}
    for key in ["peak_a", "rms_a"]:

        def values(x, key=key):
            return np.array([q[key] for q in [x["phase"], *x["devices"].values()]])

        stats[key] = abs(values(s) - values(t)).max()
    stats["conversion_span_w"] = float(
        np.ptp(
            [
                a["powers_w"][k]
                for a in [s, t]
                for k in ["converted_flux", "converted_torque"]
            ]
        )
    )
    return stats


def analyze():
    cost = read(Path(os.environ["HOLD"]))["pilot54"]
    last = cost["receipts"][-1]
    require(last["status"] == "complete", "incomplete")
    base = F / last["batch"]
    rows = []
    devices = []
    pulse_rows = []
    totals = {}
    blocks = []
    for dt in PLAN["eligible_grids"]:
        for stop in ENDS:
            m = read(base / f"{stop}-{dt}.json")
            path = F / str(stop) / f"trace-{dt}.npz"
            require(sha(path) == m["trace"], "hash")
            with np.load(path) as z:
                trace = {k: z[k] for k in z.files}
            s = m["summary"]
            require(
                all(s["checks"].values()) and max(trace["distance_a"]) <= 1.27, "block"
            )
            blocks.append(
                {
                    "stop": stop,
                    "dt": dt,
                    "peak_a": trace["amps"].max(),
                    "max_distance_a": trace["distance_a"].max(),
                    "min_pivot_h": min(trace["min_pivot"]),
                    "residual_w": s["closure_w"]["total"],
                    "timing_ns": s["gates"]["max_delay_ns"],
                    "sha256": m["trace"],
                }
            )
        if dt == 50:
            save(
                DEST / "wave.csv",
                [
                    {"us": ns / 1000, "nm": nm, **dict(zip("ABCD", amps, strict=True))}
                    for ns, nm, amps in zip(
                        trace["ns"][19::20],
                        trace["nm"][19::20],
                        trace["amps"][19::20],
                        strict=True,
                    )
                ],
            )
        (old,) = stream(dt, START, STOP)
        for name, t in [("sampled_PI", old), ("compare_clamp", trace)]:
            s, p, r = summary(t, dt)
            totals[f"{name}_{dt}"] = s
            label = {"control": name, "grid_ns": dt}
            rows.append({**label, **r})
            pulse_rows.extend({**label, **q} for q in p)
            for device, a in s["devices"].items():
                for k in range(4):
                    devices.append(
                        {
                            **label,
                            "device": device,
                            "phase": "ABCD"[k],
                            **{x: v[k] for x, v in a.items()},
                        }
                    )
        print(
            dt,
            [
                (round(x["converted_torque"], 3), round(x["abs_deficit_mwb"], 3))
                for x in rows[-2:]
            ],
        )
    drift = compare(totals["compare_clamp_100"], totals["compare_clamp_50"])
    print(drift)
    checks = fields()
    require(
        len(checks) == 260 and all(r["verdict"] == "pass" for r in checks), "coverage"
    )
    require(
        drift["peak_a"] <= 1
        and drift["rms_a"] <= 0.5
        and drift["conversion_span_w"] <= 50,
        "numerical disagreement",
    )
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        require(
            b["converted_torque"] - a["converted_torque"] > 50
            and b["abs_deficit_mwb"] < a["abs_deficit_mwb"],
            "pilot stop",
        )
    for path in (F / str(n) / "frozen.json" for n in ENDS):
        for q in read(path):
            require(q["sha256"] == digest(q["prediction"]), "freeze")
    persist(
        DEST / "probes.json",
        [
            {"state": q, "validation": read(f.parent / (q["label"] + "-check.json"))}
            for f in (F / str(n) / "frozen.json" for n in ENDS)
            for q in read(f)
        ],
    )
    for name, data in [
        ("blocks", blocks),
        ("checks", checks),
        ("devices", devices),
        ("pulses", pulse_rows),
        ("power", rows),
    ]:
        save(DEST / (name + ".csv"), data)
    persist(DEST / "results.json", {"windows": totals, "drift": drift})
    persist(DEST / "cost.json", cost)


if __name__ == "__main__":
    analyze()
