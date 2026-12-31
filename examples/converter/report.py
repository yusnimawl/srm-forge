"""Summarize interrupted startup only. No extrapolation to settled operation."""

import csv
import hashlib
from pathlib import Path

import numpy as np

from .field import local, trace
from .m01 import CFG, TOP, read, require, save, sha

PHASES = "ABCD"


def write(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def square(a, b):
    return (a * a + a * b + b * b) / 3


def paths(g):
    upper, lower = g // 2, g % 2
    return upper + lower - 1, {
        "upper": upper,
        "lower": lower,
        "to_positive": 1 - lower,
        "from_negative": 1 - upper,
    }


def summarize(x, step, info):
    t = x[:, 0]

    require(np.max(abs(t - np.arange(len(x)) * step * 1e-9)) < 1e-14, "time")
    amps = x[:, 3:7]
    a, b = amps[:-1], amps[1:]
    mid = (a + b) / 2
    i2 = square(a, b)
    high = np.maximum(a, b)
    sign, masks = paths(x[:-1, 27:31])
    p0, p1 = (sign * a).sum(1), (sign * b).sum(1)
    link = (p0 + p1) / 2
    bus = CFG["bus_v"]
    phases = []
    devices = []
    motor = info["motor"]
    for j, p in enumerate(PHASES):
        rms = np.sqrt(i2[:, j].mean())
        phases.append(
            {
                "step_ns": step,
                "phase": p,
                "peak_a": amps[:, j].max(),
                "rms_a": rms,
                "density_a_mm2": rms / motor["area_mm2"] / motor["paths"],
                "dc_w": rms**2 * motor["resistance"],
            }
        )
        for name, mask in masks.items():
            on = mask[:, j]
            drop = CFG["switch_v" if name in ("upper", "lower") else "diode_v"]
            devices.append(
                {
                    "step_ns": step,
                    "phase": p,
                    "path": name,
                    "peak_a": (high[:, j] * on).max(),
                    "rms_a": np.sqrt((i2[:, j] * on).mean()),
                    "fraction": np.mean(on * (high[:, j] > 0)),
                    "conduction_w": (mid[:, j] * on).mean() * drop,
                }
            )
    stored = (x[-1, 2] - x[0, 2]) / t[-1]
    flux = (mid * np.diff(x[:, 7:11], axis=0)).sum() / t[-1]
    heat = sum(p["dc_w"] for p in phases)
    drops = sum(d["conduction_w"] for d in devices)
    terminal = (mid * x[:-1, 11:15]).sum(1).mean()
    em = x[:-1, 1].mean()
    # A linear interval may cross zero net bridge current. Integrate both signs.
    low, hi = np.minimum(p0, p1), np.maximum(p0, p1)
    returned = np.where(hi <= 0, -link, np.minimum(low, 0) ** 2 / (2 * np.maximum(hi - low, 1e-20)))
    j, k = np.unravel_index(amps.argmax(), amps.shape)
    ledger = {
        "step_ns": step,
        "until_us": t[-1] * 1e6,
        "peak_a": amps[j, k],
        "phase": PHASES[k],
        "peak_us": t[j] * 1e6,
        "link_min_a": low.min(),
        "link_peak_a": hi.max(),
        "link_mean_a": link.mean(),
        "link_rms_a": np.sqrt(square(p0, p1).mean()),
        "returned_mean_a": returned.mean(),
        "returned_j": bus * returned.mean() * t[-1],
        "net_j": link.mean() * bus * t[-1],
        "link_w": link.mean() * bus,
        "conduction_w": drops,
        "terminal_w": terminal,
        "dc_w": heat,
        "stored_rate_w": stored,
        "flux_work_less_storage_w": flux - stored,
        "coenergy_w": em,
        "bridge_error_w": link.mean() * bus - drops - terminal,
        "circuit_error_w": terminal - heat - flux,
        "conversion_error_w": flux - stored - em,
    }
    return ledger, phases, devices


def delays(x):
    """Measure accepted edge latencies. Short pulses may never reach the gate."""
    events = []
    for j, phase in enumerate(PHASES):
        for bit, name in ((2, "upper"), (1, "lower")):
            cmd = x[:, 23 + j].astype(int) & bit
            gate = x[:, 27 + j].astype(int) & bit
            edges = np.flatnonzero(np.diff(cmd)) + 1
            for k in np.flatnonzero(np.diff(gate)) + 1:
                start = edges[np.searchsorted(edges, k, side="right") - 1]
                require(start <= k and cmd[start] == gate[k], "gate without command")
                ns = round((x[k, 0] - x[start, 0]) * 1e9, 5)
                expected = CFG["blank_ns"] + CFG["turn_on_ns"] if gate[k] else CFG["turn_off_ns"]
                require(abs(ns - expected) <= CFG["checks"]["timing_ns"], "timing error")
                events.append(
                    {
                        "phase": phase,
                        "switch": name,
                        "on": int(gate[k] > 0),
                        "command_us": x[start, 0] * 1e6,
                        "effective_us": x[k, 0] * 1e6,
                        "delay_ns": ns,
                    }
                )
    return events


def audit(x, table):
    vals = []
    for row in x:
        flux, jac, _ = local(table, row[0] * TOP / 10, row[3:7])
        require(abs(flux - row[7:11]).max() < 1e-10, "flux transcription")
        vals.append(np.linalg.eigvalsh(jac)[0] * 1e6)
    return np.array(vals)


def samples(x, ev):
    rows = []
    sign, _ = paths(x[:, 27:31])
    link = (x[:, 3:7] * sign).sum(1)
    # Include gate edges, their previous sample, the last microsecond and all extrema.
    changes = np.flatnonzero(np.any(np.diff(x[:, 15:], axis=0) != 0, axis=1))
    idx = np.unique(
        np.r_[
            np.arange(0, len(x), 20),
            changes,
            changes + 1,
            x[:, 3:7].argmax(0),
            link.argmin(),
            link.argmax(),
            np.flatnonzero(x[:, 0] >= x[-1, 0] - 1e-6),
        ]
    )
    for n in idx:
        r = {"us": x[n, 0] * 1e6, "min_uh": ev[n], "link_a": link[n]}
        for name, start in [
            ("amp", 3),
            ("path_v", 11),
            ("adc_a", 15),
            ("duty", 19),
            ("cmd", 23),
            ("gate", 27),
        ]:
            for j, p in enumerate(PHASES):
                r[f"{name}_{p}"] = round(x[n, start + j], 7)
        rows.append(r)
    return rows


def plot(dest, x, ev, checks):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(3, 1, figsize=(10, 8), layout="constrained", height_ratios=[1.25, 1, 1])
    t = x[:, 0] * 1e6
    for j, p in enumerate(PHASES):
        ax[0].plot(t, x[:, 3 + j], label=p, color=["#974477", "#21836d", "#bf5916", "#595477"][j])
    ax[0].legend(ncol=4, loc="upper left")
    ax[0].set(
        title="M01-r1   /   Switched startup only · 295 V, 18,961.8 rpm, 20 kHz",
        ylabel="Phase current (A)",
        xlabel="Time (µs)",
        xlim=(0, t[-1]),
    )
    zoom = t >= 1139
    ax[1].plot(t[zoom], ev[zoom], color="#983c39")
    ax[1].axhline(0, color="black", lw=0.8)
    ax[1].set(
        title="The local incremental matrix loses positive definiteness",
        ylabel="Smallest eigenvalue (µH)",
        xlabel="Time (µs)",
    )
    for j, k in enumerate(["local_min_uh", "fe_min_uh"]):
        bars = ax[2].bar(
            np.arange(3) + (j - 0.5) * 0.32,
            [p[k] for p in checks],
            0.32,
            label=["Local", "Nonlinear field"][j],
            color=["#974477", "#21836d"][j],
        )
        ax[2].bar_label(bars, fmt="%.1f")
    ax[2].set(
        xticks=np.arange(3),
        xticklabels=["Near peak", "Before stop", "Frozen neighbor"],
        ylabel="Smallest eigenvalue (µH)",
        ylim=(-90, 400),
    )
    ax[2].axhline(0, color="black", lw=0.8)
    ax[2].legend(ncol=2)
    for a in ax:
        a.spines[["right", "top"]].set_visible(False)
    fig.savefig(dest / "diagnostic.png", dpi=150)
    plt.close(fig)


def report(root: Path):
    info = read(root / "input.json")
    field = read(root / "field.json")
    require(
        field["key"] == sha(root / "refine.bin") + sha(root / "input.json") and info["config"] == CFG,
        "field identity",
    )
    rows = np.load(root / "table.npy")
    require(hashlib.sha256(rows.tobytes()).hexdigest() == info["table_sha256"], "table drift")
    dest = root / "report"
    dest.mkdir(exist_ok=True)
    checks = []
    for p in field["probes"]:
        s, f = p["local"], p["fe"]
        checks.append(
            {
                "label": p["label"],
                "deg": p["deg"],
                "us": p["time_us"],
                "local_min_uh": s["min_uh"],
                "fine_min_uh": p["fine"]["min_uh"],
                "fe_min_uh": f["min_uh"],
                "flux_error_mwb_turn": 1000 * np.max(abs(np.subtract(s["wb_turn"], f["wb_turn"]))),
                "local_nm": s["nm"],
                "fe_nm": f["nm"],
                "torque_error_w": abs(s["nm"] - f["nm"]) * TOP * np.pi / 30,
            }
        )
    ledger, phases, devices, events = [], [], [], []
    for name, step in [("pilot", 100), ("refine", 50)]:
        x = trace(root, name)
        ev = audit(x, (rows, info["di_a"]))
        summary, ph, dev = summarize(x, step, info)
        require(
            ev.min() < 0
            and any(c["flux_error_mwb_turn"] > 1000 * CFG["checks"]["flux_wb_turn"] for c in checks),
            "unexpected outcome",
        )
        summary.update(first_nonpositive_us=x[np.argmax(ev <= 0), 0] * 1e6, last_min_uh=ev[-1])
        events.extend({"step_ns": step, **e} for e in delays(x))
        ledger.append(summary)
        phases.extend(ph)
        devices.extend(dev)
    for key, records in [
        ("startup", ledger),
        ("edges", events),
        ("phases", phases),
        ("devices", devices),
        ("field", checks),
        ("trace", samples(x, ev)),
    ]:
        write(dest / (key + ".csv"), records)
    plot(dest, x, ev, checks)
    save(
        dest / "result.json",
        {
            "id": "M01-r1",
            "status": "early stop",
            "validity": "miss",
            "shaft_w": None,
            "unresolved": ["shaft", "peak", "switch RMS", "density", "pack", "thermal"],
            "startup": ledger,
            "field": field,
            "traces": {k: read(root / (k + ".json")) for k in ("pilot", "refine")},
        },
    )
