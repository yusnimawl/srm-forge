"""Test whole-path reuse with interval bounds on delayed ADC, PWM and linkage."""

import csv

import numpy as np

from ..r41.coverage import (
    BASE,
    CFG,
    GRID,
    OMEGA,
    PERIOD,
    PITCH_NS,
    R,
    bounds,
    build,
    chart,
    mask,
    require,
)

DEST = BASE / "m01-r42"


def levels(t, offset, low, high):
    """Bound each duty. Allow any initial PI memory and any unobserved sample."""
    b = CFG["bridge"]
    quantum = b["adc_max_a"] / (2 ** CFG["config"]["adc_bits"] - 1)
    age = (t[:-1] + offset - PERIOD // 2) % PERIOD
    latches, idx = np.unique(t[:-1] - age, return_inverse=True)
    samples = latches - PERIOD
    enable = mask(samples)
    gain = b["kp_v_a"]
    ki = b["ki_v_as"] / CFG["config"]["control_hz"]
    cap = CFG["control"]["cap_a"]
    floor = np.zeros((len(samples), 4))
    ceiling = np.ones_like(floor)
    maximum = np.full(4, 295.0)
    for j, s in enumerate(samples):
        if s >= t[0]:
            k = int((s - t[0]) // GRID)
            e_min = cap - high[k] - quantum / 2
            e_max = cap - low[k] + quantum / 2
            floor[j] = gain * e_min / 295
            # Zero lower bound on updated integrator. Its upper bound assumes
            # the maximum positive update even when anti-windup might freeze it.
            delta = np.where(gain * e_min >= 295, 0.0, ki * np.maximum(0, e_max))
            maximum = np.minimum(295, maximum + delta)
            ceiling[j] = (gain * e_max + maximum) / 295
        maximum[~enable[j]] = 0
    width = 2 * np.minimum(age, PERIOD - age)[:, None] / PERIOD
    certain = (floor[idx] > width + 1e-10) & enable[idx]
    possible = (ceiling[idx] >= width - 1e-10) & enable[idx]
    return enable[idx], certain, possible


def held(command, delay):
    count = delay // GRID + 1
    cum = np.cumsum(command, axis=0, dtype=np.int32)
    result = np.zeros_like(command, dtype=bool)
    result[count - 1 :] = (
        cum[count - 1 :] - np.vstack([np.zeros(4), cum[:-count]])
    ) == count
    return result


def admissible(model, start, offset, j):
    shift = j * PITCH_NS
    t = np.arange(
        int(np.ceil((start + shift) / GRID)) * GRID,
        int(start + shift + PITCH_NS) + 1,
        GRID,
    )
    a = (t - shift) * 1e-9 * OMEGA
    if j == 0:
        a[0] = model.x[0]
    require(a[0] >= model.x[0] and a[-1] <= model.x[-1], "angle")
    low, high, lo, hi = bounds(model, a)
    enable, certain, possible = levels(t, offset, low, high)
    vmin = 295.0 * (held(certain, 600).astype(int) + held(enable, 600)) - 297.0
    vmax = 293.0 - 295.0 * (held(~possible, 200).astype(int) + held(~enable, 200))
    require(np.all(vmin <= vmax), "bridge")
    active = (low[1:] > 0) & (low[:-1] > 0)

    def mismatch(direction, voltage, amps, left, right):
        inc = direction * GRID * 1e-9 * (voltage - R * (amps[1:] + amps[:-1]) / 2)
        inc = np.where(active, inc, left[1:] - right[:-1])
        total = np.vstack([np.zeros(4), np.cumsum(inc, axis=0)])
        return np.max(np.maximum.accumulate(left - total, axis=0) + total - right)

    gap = max(0, mismatch(1, vmin, high, lo, hi), mismatch(-1, vmax, low, -hi, -lo))
    return {
        "start_us": start / 1000,
        "shift": j,
        "offset": offset / PERIOD,
        "phase_ns": (shift + offset + 25000) % PERIOD - 25000,
        "gap_mwb": gap * 1000,
        "excluded": bool(gap > 1e-9),
    }


def report():
    DEST.mkdir(exist_ok=True)
    out = []
    for start, m in [(275000, build()[0]), (825000, chart())]:
        require(not admissible(m, start, 0, 0)["excluded"], "exclude own")
        group = [
            admissible(m, start, o, j)
            for o in range(0, PERIOD, PERIOD // 4)
            for j in range(3, 67)
        ]
        ok = [r["phase_ns"] for r in group if not r["excluded"]]
        print(start, len(ok), min(ok, default=None), max(ok, default=None))
        out.extend(group)
    with (DEST / "schedule.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out[0], lineterminator="\n")
        w.writeheader()
        w.writerows(out)


if __name__ == "__main__":
    report()
