"""Necessary voltage and linkage conditions for reusing a whole trajectory chart."""

import csv

import numpy as np

from ..r33.replay import R
from ..r35.local import build
from ..r37.plan import BASE, CFG, require
from ..r39.model import chart

DEST = BASE / "m01-r41"
GRID = 50
PERIOD = 50000
RATE = CFG["config"]["rpm"] / 10
PITCH_NS = 1e9 / RATE
OMEGA = RATE * np.pi / 3
RADIUS = 1.27


def mask(sample_ns):
    cfg = CFG["config"]
    count = cfg["encoder_counts"]
    turns = np.floor(sample_ns * 1e-9 * (cfg["rpm"] / 60) * count) / count
    angle = (6 * turns[:, None] - np.arange(4) / 4) % 1 * 60
    return (angle >= CFG["control"]["on_deg"]) & (angle < CFG["control"]["off_deg"])


def bounds(model, angle):
    center = model.u(angle)
    link = model.p(angle)
    thickness = RADIUS * np.linalg.norm(model.H(angle), axis=2)
    return center - RADIUS, center + RADIUS, link - thickness, link + thickness


def contradictions(t, on, age, low, high, lo, hi, must_on=None):
    """Only closed paths constrain upper increments. An open diode adds slack.
    Sum the possible increments and compare every pair of endpoint intervals.
    """
    dt = GRID * 1e-9
    vmin = np.where(on & (age[:, None] >= 600), -2.0, -297.0)
    if must_on is not None:
        vmin = np.where(must_on, 293.0, vmin)
    vmax = np.where(~on & (age[:, None] >= 200), -297.0, 293.0)
    loss_lo = R * (low[1:] + low[:-1]) / 2
    loss_hi = R * (high[1:] + high[:-1]) / 2
    lower = dt * (vmin - loss_hi)
    upper = dt * (vmax - loss_lo)
    # Relax both limits wherever a zero current could break conduction.
    positive = (low[1:] > 0) & (low[:-1] > 0)
    lower = np.where(positive, lower, lo[1:] - hi[:-1])
    upper = np.where(positive, upper, hi[1:] - lo[:-1])

    def violation(a, b, y):
        total = np.vstack([np.zeros(4), np.cumsum(y, axis=0)])
        return np.maximum.accumulate(a - total, axis=0) + total - b

    mismatch = np.maximum(violation(lo, hi, lower), violation(-hi, -lo, -upper))
    require(len(t) == len(mismatch) and np.all(lo <= hi), "interval")
    return mismatch


def check(model, start, offset, j, span=PITCH_NS, rotate=0):
    shift = j * PITCH_NS
    begin = int(np.ceil((start + shift) / GRID)) * GRID
    t = np.arange(begin, int(np.floor((start + shift + span) / GRID)) * GRID + 1, GRID)
    angle = (t - shift) * 1e-9 * OMEGA - rotate * np.pi / 3
    require(
        angle[0] >= model.x[0] - 1e-14 and angle[-1] <= model.x[-1], "angular domain"
    )
    if j == 0 and abs(angle[0] - model.x[0]) < 1e-14:
        angle[0] = model.x[0]
    latest = t[:-1] - (t[:-1] + offset - PERIOD // 2) % PERIOD
    # One sample of latency precedes each command. Permit any PWM duty.
    sample = latest - PERIOD
    on = mask(sample)
    age = t[:-1] - latest
    limits = bounds(model, angle)
    m = contradictions(t, on, age, *limits)
    # Minimum duty given the largest in-domain sample, half a count
    # for rounding, and the smallest possible integrator (zero).
    where = (sample - t[0]) // GRID
    known = where >= 0
    b = CFG["bridge"]
    q = b["adc_max_a"] / (2 ** CFG["config"]["adc_bits"] - 1)
    duty = np.zeros_like(on, dtype=float)
    duty[known] = np.minimum(
        1,
        (CFG["control"]["cap_a"] - limits[1][where[known]] - q / 2) * b["kp_v_a"] / 295,
    )
    # The high level must persist through all rise-delay samples. Carrier
    # distance to the nearest peak is maximal at an endpoint or the trough.
    far = np.maximum(abs(age - 600), age)
    far = np.where(
        (age >= PERIOD // 2) & (age - 600 <= PERIOD // 2),
        PERIOD // 2,
        np.where(age - 600 > PERIOD // 2, PERIOD - (age - 600), far),
    )
    high = on & (age[:, None] >= 600) & (duty > far[:, None] * 2 / PERIOD + 1e-10)
    tighter = contradictions(t, on, age, *limits, high)
    require(tighter.max() >= m.max() - 1e-10, "nested voltage sets")
    loose = m.max() > 1e-9
    m = tighter
    k, p = np.unravel_index(np.argmax(m), m.shape)
    return {
        "start_us": start / 1000,
        "offset": offset / PERIOD,
        "shift_pitches": j,
        "mask_excluded": bool(loose),
        "excluded": bool(m[k, p] > 1e-9),
        "gap_mwb": max(m[k, p], 0) * 1000,
        "phase": "ABCD"[p],
        "worst_ns": t[k],
    }


def report():
    DEST.mkdir(exist_ok=True)
    data = []
    for model, start in [(build()[0], 275000), (chart(), 825000)]:
        own = check(model, start, 0, 0)
        require(not own["excluded"], "registered prefix rejected")
        for offset in range(0, PERIOD, PERIOD // 4):
            group = [check(model, start, offset, j) for j in range(3, 67)]
            data.extend(group)
            print(
                start,
                offset,
                sum(r["mask_excluded"] for r in group),
                sum(r["excluded"] for r in group),
                round(np.median([r["gap_mwb"] for r in group]), 4),
            )
    with (DEST / "translation.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)


if __name__ == "__main__":
    report()
