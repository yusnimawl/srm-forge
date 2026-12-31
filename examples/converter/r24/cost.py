"""Estimate cost for the measured chart density under different reuse assumptions."""

import numpy as np

from ..r22.model import knots
from ..r23.run import BASE, CFG, read


def windows():
    # Count distinct sequences of the last eleven scheduled firing masks
    # for the actual encoder clock. This contains no assumed current feedback.
    f = CFG["config"]["control_hz"]
    ctrl = CFG["control"]
    counts = CFG["config"]["encoder_counts"]
    rate = CFG["config"]["rpm"] / 10
    out = []
    for tick in range(208):
        pitch = np.arange(2, 66)[:, None]
        times = (pitch + tick / 208) / rate
        phase = (0.5 - np.array([0, 0.25, 0.5, 0.75])) % 1
        samples = (np.floor(times * f - phase) + phase).ravel()
        turns = (
            np.floor((samples[:, None] - np.arange(11)) / f * rate / 6 * counts)
            / counts
        )
        theta = (turns[:, :, None] * 6 - np.arange(4) / 4) % 1 * 60
        on = (theta >= ctrl["on_deg"]) & (theta < ctrl["off_deg"])
        bits = np.packbits(on.reshape(len(on), -1), axis=1)
        out.append(len(np.unique(bits, axis=0)))
    return np.array(out)


def costs():
    rows = list(knots())
    span = (rows[-1]["theta"] - rows[0]["theta"]) * 624 / np.pi
    density = 208 * (len(rows) - 1) / span
    dt = []
    for n in (17, 19, 20, 21, 22):
        ledger = read(BASE / f"m01-r{n}/ledger.json")
        dt.extend(r["end_s"] - r["start_s"] for r in ledger[1:])
    steps = sum(int(np.ceil(64 * 1e9 / (1896.18 * n))) * 4 for n in [200, 100, 50])
    w = windows()
    return {
        "pitches_per_offset": 64,
        "steps": steps,
        "observed_cells": len(rows) - 1,
        "observed_ticks": span,
        "pitch_cells": int(np.ceil(density)),
        "warm_samples": len(dt),
        "warm_median_s": float(np.median(dt)),
        "mask_histories_min": int(w.min()),
        "mask_histories_max": int(w.max()),
        "mask_histories_mean": float(w.mean()),
        "cases": [
            {
                "paths": n,
                "fields": int(n * 2 * np.ceil(density)),
                "median_time_s": n * 2 * np.ceil(density) * np.median(dt),
            }
            for n in [1, 2, 4, 6, 8, 12, 20]
        ],
    }
