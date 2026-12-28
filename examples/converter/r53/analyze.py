"""Screen controller feasibility on recorded currents, never on extrapolated flux laws."""

import csv
import os
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ..r8.audit import reference
from ..r48.plan import BASE, ENDS, OUT, PITCH, START, persist, read, require, sha
from ..r49.report import result, save, stream
from ..r51.guard import guarded
from .control import CFG, CTRL, RPM, cases, compile_bridge, gates

R = CFG["winding"]["resistance"]
OMEGA = RPM * np.pi / 30
BUS = 295
ON, OFF = [CTRL[k] / 60 for k in ("on_deg", "off_deg")]
# Same 63 complete occurrences per phase, with 100 us available after off.
BEGIN = (np.arange(4, 67)[:, None] + np.arange(4) / 4 + ON) * PITCH
END = BEGIN + (OFF - ON) * PITCH
TAIL = END + 100000


def index_at(ns, step):
    x = (ns - START) / step
    return np.floor(x).astype(int), x % 1


def state(x, ns, step):
    j, t = index_at(ns, step)
    l = x[j, np.arange(4)]
    return l + t * (x[j + 1, np.arange(4)] - l)


def integral(x, step):
    # Piecewise constant input. mV s (mWb turn) for volts, ns for 1e6.
    return np.vstack([np.zeros(4), np.cumsum(x, axis=0, dtype=float)]) * (step * 1e-6)


def span(y, t0, t1, step):
    return state(y, t1, step) - state(y, t0, step)


def ideal_path(d, n):
    i, psi, v = [d[f"{k}_{n}"] for k in ("amps", "psi", "applied_v")]
    diff = np.diff(np.vstack([psi, d[f"end_psi_{n}"]]), axis=0)
    require(abs(diff * n * 1e9 / PITCH + R * i - v).max() < 1e-7, "ideal KVL")
    mid = 0.5 * (i + np.roll(i, -1, axis=0))
    starts = np.arange(4) * n // 4 + round(ON * n)
    ends = starts + round((OFF - ON) * n)

    def at(x, k):
        return x[k % n, np.arange(4)]

    pulse = integral(np.tile(v, (2, 1)), PITCH / n)
    # Accumulated integrals include resistive work and are not periodic.
    voltage = pulse[ends, np.arange(4)] - pulse[starts, np.arange(4)]
    segment = (np.arange(round((OFF - ON) * n))[:, None] + starts) % n
    drop = i[segment, np.arange(4)].sum(axis=0) * R * PITCH / n * 1e-6
    require(
        abs(drop - voltage + at(psi, ends) * 1000 - at(psi, starts) * 1000).max()
        < 1e-7,
        "cross-pitch KVL",
    )
    enabled = ((np.arange(n)[:, None] - starts) % n) < len(segment)
    on_max = (mid * BUS)[enabled].sum() / n
    on_work = (mid * v)[enabled].sum() / n
    flux_start = at(psi, starts) * 1000
    flux_end = at(psi, ends) * 1000
    positive = np.maximum(v, 0)
    negative = np.minimum(v, 0)
    return {
        "grid": n,
        "on_rail_w": on_max,
        "on_curtailment_w": on_max - on_work,
        "on_work_w": on_work,
        "outside_w": (mid * v)[~enabled].sum() / n,
        "incoming_w": (positive * mid).sum() / n,
        "return_w": -(negative * mid).sum() / n,
        "resistance_w": R * (i * mid).sum() / n,
        "loop_w": (diff * mid).sum() * 1e9 / PITCH,
        "terminal_w": (v * mid).sum() / n,
        "on_vs_mwb": voltage,
        "start_mwb": flux_start,
        "end_mwb": flux_end,
        "start_a": at(i, starts),
        "end_a": at(i, ends),
        "zero_a": i[0],
        "rms_a": np.sqrt(np.mean(i * i, axis=0)),
        "on_r_mwb": voltage - flux_end + flux_start,
    }


def repeat_ideal(d, n, ns):
    pos = (ns / PITCH % 1) * n
    j = np.floor(pos).astype(int)
    f = (pos - j)[:, None]
    i = d[f"amps_{n}"]
    return (1 - f) * i[j % n] + f * i[(j + 1) % n]


def archived(step):
    keys = ("prior_amps", "amps", "prior_flux", "flux", "prior_nm", "nm", "gates")
    data = {k: [] for k in keys}
    for t in stream(step, START, ENDS[-1]):
        for k in keys:
            data[k].append(t[k])
    return {k: np.concatenate(v) for k, v in data.items()}


def observed(t, step, ideal):
    v = np.array([-297.0, -2.0, 0.0, 293.0])[t["gates"].astype(int)]
    i = np.vstack((t["prior_amps"], t["amps"][-1]))
    psi = np.vstack((t["prior_flux"], t["flux"][-1]))
    start = state(psi, BEGIN, step) * 1000
    end = state(psi, END, step) * 1000
    r = span(integral(R * (t["prior_amps"] + t["amps"]) / 2, step), BEGIN, END, step)
    cmd = span(integral(v, step), BEGIN, END, step)
    block = end - start + r - cmd
    # Return includes the two 1 V drops, charged separately below.
    reverse = span(integral((t["gates"] == 0) * 590, step), BEGIN, END, step)
    chop = span(integral((t["gates"] == 1) * 295, step), BEGIN, END, step)
    ideal_cap = BUS * (END - BEGIN) * 1e-6 - ideal["on_vs_mwb"]
    drops = 2 * (END - BEGIN) * 1e-6
    before = ideal["start_mwb"] - start
    resist = r - ideal["on_r_mwb"]
    total = ideal["end_mwb"] - end
    require(
        np.max(
            abs(before + reverse + chop + drops - ideal_cap + resist - block - total)
        )
        < 1e-7,
        "linkage accounting",
    )
    metrics = {
        "start_gap": before,
        "return_state": reverse,
        "freewheel": chop,
        "drops": drops,
        "ideal_curtailment": -ideal_cap,
        "resistance": resist,
        "open_and_grid": -block,
        "end_gap": total,
        "observed_r": r,
        "observed_start": start,
        "observed_end": end,
        "observed_on_a": state(i, BEGIN, step),
        "observed_off_a": state(i, END, step),
    }
    return [
        {"pitch": j + 4, "phase": ph, **{k: a[j, h] for k, a in metrics.items()}}
        for j in range(len(start))
        for h, ph in enumerate("ABCD")
    ]


def powers(t, step):
    xi = t["prior_nm"]
    xf = t["nm"]
    # Integrate the linear torque on each clipped interval, splitting zero crossings.
    ns = START + np.arange(len(xi)) * step
    rows = []
    for k in [0, 1]:
        start = (4 + 32 * k) * PITCH
        stop = start + 32 * PITCH
        j = (ns < stop) & (ns + step > start)
        a = np.maximum(start, ns[j])
        b = np.minimum(stop, ns[j] + step)
        left = xi[j] + (xf[j] - xi[j]) * ((a - ns[j]) / step)
        right = xi[j] + (xf[j] - xi[j]) * ((b - ns[j]) / step)
        hi = np.maximum(left, right)
        lo = np.minimum(left, right)
        neg = np.minimum(hi + lo, 0) / 2
        split = (hi > 0) & (lo < 0)
        neg[split] = -0.5 * lo[split] ** 2 / (hi[split] - lo[split])
        w = (b - a) * OMEGA / (stop - start)
        net = w @ ((left + right) / 2)
        account = read(BASE / f"m01-r{49 + k}/window-{1 + k}.json")[str(step)]
        require(abs(net - account["powers_w"]["converted_torque"]) < 1e-5, "torque")
        rows.append(
            {
                "window": k + 1,
                "grid_ns": step,
                "positive_w": net - w @ neg,
                "negative_w": w @ neg,
                "net_w": net,
            }
        )
    return rows


def verify_feedback(g, u, t, step):
    require(np.array_equal(g, t["gates"]), "bridge mismatch")
    measured = np.array(
        [
            s["request"]
            for j in range(len(ENDS))
            for s in result(OUT / f"block-{j:02}", step)[1]["samples"]
        ]
    )
    require(np.max(abs(measured - u[:: 50000 // step])) < 1e-12, "PI mismatch")
    return int(g.size)


def partition(t, step):
    # Fractional endpoints at pitch and commutation boundaries. Integrate
    # the recorded linear current exactly over each selected interval.
    ns = (START + np.arange(len(t["nm"])) * step)[:, None]
    rows = []
    for win in range(2):
        start = (4 + 32 * win) * PITCH
        end = start + 32 * PITCH
        g = t["gates"]

        def charge(a, b, duration=end - start):
            low = np.clip((a - ns) / step, 0, 1)
            high = np.clip((b - ns) / step, 0, 1)
            i = t["prior_amps"]
            return (
                (high - low)
                * step
                / duration
                * (i + (t["amps"] - i) * (low + high) / 2)
            )

        q = charge(start, end)
        # Select the nearest pulse center. Non-overlapping windows are
        # separated by hundreds of microseconds on each phase.
        offset = np.arange(4) / 4
        pitch = np.rint((ns + step / 2) / PITCH - offset - (ON + OFF) / 2) + offset
        on = charge(
            np.maximum(start, (pitch + ON) * PITCH),
            np.minimum(end, (pitch + OFF) * PITCH),
        )
        on = np.maximum(on, 0.0)
        rail = BUS * on.sum()
        ret = 2 * BUS * on[g == 0].sum()
        chop = BUS * on[g == 1].sum()
        drop = 2 * on.sum()
        voltage = np.array([-297.0, -2.0, 0.0, 293.0])[g.astype(int)]
        outside = ((q - on) * voltage).sum()
        account = read(BASE / f"m01-r{49 + win}/window-{win + 1}.json")[str(step)]
        require(
            abs(rail - ret - chop - drop + outside - account["powers_w"]["terminal"])
            < 1e-6,
            "terminal split",
        )
        rows.append(
            {
                "window": win + 1,
                "grid_ns": step,
                "on_rail_w": rail,
                "on_return_penalty_w": ret,
                "on_chop_penalty_w": chop,
                "on_drops_w": drop,
                "outside_w": outside,
                "on_work_w": rail - ret - chop - drop,
            }
        )
    return rows


def screen(lib, name, c, track, i, step, ideal, t):
    g, u = gates(lib, c, i, step)
    validated = (
        verify_feedback(g, u, t, step)
        if name == "frozen" and track == "observed"
        else 0
    )
    # Ignore the initialization prefix. Use all four phases with equal weight.
    j0 = round((4 * PITCH - START) / step)
    j1 = round((68 * PITCH - START) / step)
    active = u[j0:j1]
    active = active[active >= 0]
    voltage = np.array([-295.0, 0.0, 0.0, 295.0])[g] - 2 * c.drops
    # Diagnostic terminal work on a prescribed path, not predicted output.
    work = integral(voltage[:-1] * ((i[:-1] + i[1:]) / 2), step)
    prescribed = span(work, BEGIN, END, step).sum() * 1e6 / (len(BEGIN) * PITCH)
    accum = integral(voltage, step)
    on = span(accum, BEGIN, END, step)
    tail = span(accum, END, TAIL, step)
    # Remaining shortfall versus the voltage integral on the archived ideal current.
    deficit = ideal["on_vs_mwb"] - on
    # Extra commanded V·s after ideal turn-off versus an ideal full return rail.
    extra = tail + 29.5
    return {
        "case": name,
        "track": track,
        "grid_ns": step,
        "verified_gate_values": validated,
        "on_mwb": on.mean(),
        "prescribed_on_w": prescribed,
        "shortfall_mwb": deficit.mean(),
        "mean_abs_mwb": abs(deficit).mean(),
        "p95_abs_mwb": np.percentile(abs(deficit), 95),
        "post_off_excess_mwb": extra.mean(),
        "post_off_abs_mwb": abs(extra).mean(),
        "full_request_pct": 100 * np.mean(active == 1),
        "gate_edges": np.count_nonzero(g[j0 + 1 : j1] != g[j0 : j1 - 1]),
    }


def analyze(session):
    plan = Path(__file__).with_name("cases.csv")
    with plan.open() as f:
        rows = list(csv.DictReader(f))
    require(
        rows
        == [
            {"name": k, **{a: str(b) for a, b in asdict(c).items()}} for k, c in cases()
        ],
        "case registry",
    )
    root = next((Path(os.environ["OUT"]) / "coupled").glob("H-7.0-295-18961.8-*"))
    check = reference(root)
    require(
        abs(check["adjusted_field_and_closed_loops_w"][0] - 34858.207235) < 1e-5,
        "reference",
    )
    d = dict(np.load(root / "dense.npz"))
    ideal = {n: ideal_path(d, n) for n in (360, 720)}
    persist(
        session / "ideal.json",
        {**check, "paths": ideal, "dense_sha": sha(root / "dense.npz")},
    )
    lib = compile_bridge(session)
    records = []
    torque = []
    work = []
    for step in (100, 50):
        t = archived(step)
        torque.extend(powers(t, step))
        work.extend(partition(t, step))
        save(session / f"linkage-{step}.csv", observed(t, step, ideal[720]))
        ns = START + np.arange(len(t["nm"])) * step
        for track in ["observed", "ideal720", "ideal360"]:
            if track == "ideal360" and step == 100:
                continue
            n = 360 if track == "ideal360" else 720
            i = t["prior_amps"] if track == "observed" else repeat_ideal(d, n, ns)
            for name, c in cases():
                if step == 100 and (c.adc_phase % 100 or c.ctrl_phase % 100):
                    continue
                if track == "ideal360" and name not in (
                    "frozen",
                    "event_single",
                    "predict",
                    "predict_single",
                    "predict_100000",
                ):
                    continue
                records.append(screen(lib, name, c, track, i, step, ideal[n], t))
            save(session / "screen.csv", records)
    save(session / "signed.csv", torque)
    save(session / "partition.csv", work)


if __name__ == "__main__":
    guarded("corrected", 600, analyze)
