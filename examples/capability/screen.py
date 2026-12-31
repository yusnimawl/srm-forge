"""Independent-phase screening, with no requested-power ceiling."""

import itertools
import math
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np

from srmapp.drive.envelope import (
    _stroke_pairs,
    _stroke_waveforms,
    _strokes,
    _tables,
    _theta,
)
from srmapp.mechanical import mechanical_loss
from srmapp.turns import rescale_turns, ripple_half, turns_scale

from .models import BUSES, OUT, SPEEDS, digest, load_models, monitor, read, save

VERSION = "screen-1"
FRACTIONS = (1, 0.90, 0.80)


def cache_id(motor, bus, rpm, grid):
    return digest([VERSION, motor, bus, rpm, grid, FRACTIONS])


def omega(rpm):
    return rpm * math.pi / 30


def choose(t, m, w, bus, rpm, on, off, jmax):
    pitch = t.theta[-1]
    work, loop, i2, valid, start = _strokes(t, omega(rpm), bus, w.resistance, on, off)
    positive = valid & (work > 0)
    ok = positive & (i2 / pitch <= jmax**2)
    factor = m.n_phases / pitch
    counts = {
        "total": len(work),
        "periodic": int(valid.sum()),
        "rms_reject": int((positive & ~ok).sum()),
        "accepted": int(ok.sum()),
    }
    if not ok.any():
        return [], counts
    top = np.flatnonzero(ok)
    top = top[np.argsort(-work[top])[:3]]
    pulse = ok & (start == 0)
    rows = []
    for i in top:
        rows.append(
            {
                "on_deg": math.degrees(_theta(t, on[i])),
                "off_deg": math.degrees(_theta(t, off[i])),
                "cap_a": float(t.current[-1]),
                "em_nm": float(work[i] * factor),
                "loop_nm": float(loop[i] * factor),
                "rms_a": math.sqrt(i2[i] / pitch),
                "continuous": bool(start[i]),
                "single_nm": float(work[pulse].max() * factor) if pulse.any() else None,
                "start": float(start[i]),
                "on": int(on[i]),
                "off": int(off[i]),
            }
        )
    return rows, counts


def proxy(motor, rpm):
    # Speed-only specific iron loss reference from three Open slot strokes.
    iron = motor["parts"]["rotor_iron"] + motor["parts"]["stator_iron"]
    hz = rpm * motor["rotor"] / 60
    watts = np.interp(hz, [0, 530.4, 1034.28, 1591.2], [0, 98.394, 184.997, 254.9])
    return float(iron / 8.38773644 * watts * max(1, hz / 1591.2))


def tables(model, motor, grid, fractions):
    actual, m, w, res = model.design(motor["mm"])
    drive = rescale_turns(res, turns_scale(m, w))
    n, g = grid
    on, off = _stroke_pairs(n + 1, g, g)
    ok = (off - on) < n
    return (
        actual,
        m,
        w,
        res,
        on[ok],
        off[ok],
        [_tables(drive, 2 * math.pi / m.n_rotor_poles, w.current * f, n + 1) for f in fractions],
    )


def point(model, motor, bus, rpm, preset):
    a, m, w, res, on, off, ts = preset
    result = {"id": motor["id"], "kg": motor["kg"], "bus": bus, "rpm": rpm, "level": "screen"}
    if not 0 < rpm <= motor["maxrpm"] or rpm >= 20000:
        return dict(result, error="outside mechanical range")
    req = model.inputs.requirements
    area = w.copper_area * w.paths
    allrows = []
    counts = []
    for j, t in enumerate(ts):
        choices, count = choose(t, m, w, bus, rpm, on, off, area * model.inputs.j_limit)
        counts.append(count)
        allrows.extend(dict(row, table=j) for row in choices)
    result.update(counts=counts, controls=sorted(allrows, key=lambda r: -r["em_nm"]))
    drag = mechanical_loss(a, req.bearing, rpm).total_w
    for best in result["controls"]:
        amps, _, volts, _, _ = _stroke_waveforms(
            ts[best["table"]], omega(rpm), bus, w.resistance, best["on"], best["off"], best["start"]
        )
        peak = float(amps.max())
        device = peak + ripple_half(res, m, w, req, peak)[0]
        if device > 170 + 1e-7 or peak > best["cap_a"] + 1e-6:
            best["rejected"] = "peak"
            continue
        iron = proxy(motor, rpm)
        shaft = best["em_nm"] * omega(rpm) - drag - iron
        return dict(
            result,
            best=best,
            em_w=best["em_nm"] * omega(rpm),
            iron_proxy_w=iron,
            mechanical_w=drag,
            shaft_w=shaft,
            shaft_nm=shaft / omega(rpm),
            j=best["rms_a"] / area / 1e6,
            device=float(device),
            peak=peak,
            dc_w=m.n_phases * w.resistance * best["rms_a"] ** 2,
            cap_fraction=float(np.mean(amps >= best["cap_a"] - 1e-5)),
            rail_fraction=float(np.mean(abs(volts) >= bus - 1)),
            voltage_peak_avg=float(abs(volts).max()),
        )
    return dict(result, error="no feasible periodic map stroke")


@lru_cache
def models():
    return load_models()


def path(m, bus):
    return OUT / "screen" / f"{m['id']}-{bus}.json"


def refinements(rows):
    extra = set()
    for a, b in itertools.pairwise(rows):
        if "error" in a or "error" in b:
            continue
        if any((a["shaft_w"] > p) != (b["shaft_w"] > p) for p in [30000, 32000]) or any(
            (a["cap_fraction"] > f) != (b["cap_fraction"] > f) for f in [0.01, 0.2]
        ):
            extra.update(np.arange(a["rpm"] + 250, b["rpm"], 250).tolist())
    return sorted(extra)


def batch(job):
    m, bus = job
    grid = (180, 28)
    p = path(m, bus)
    model = models()[m["section"]]
    pre = tables(model, m, grid, FRACTIONS)
    records = {r["rpm"]: r for r in read(p)} if p.exists() else {}
    cancel = monitor()

    def fill(speeds):
        for rpm in speeds:
            key = cache_id(m, bus, rpm, grid)
            if records.get(rpm, {}).get("cache") == key:
                continue
            if cancel():
                raise RuntimeError("paused")
            try:
                r = point(model, m, bus, rpm, pre)
            except (ValueError, ArithmeticError) as exc:
                r = {"id": m["id"], "kg": m["kg"], "bus": bus, "rpm": rpm, "error": str(exc)}
            records[rpm] = dict(r, cache=key)
            save(p, [records[k] for k in sorted(records)])

    fill(SPEEDS)
    fill(refinements([records[k] for k in SPEEDS]))
    return (
        p.name,
        len(records),
        sum("error" in r for r in records.values()),
        round(max(r.get("shaft_w", 0) for r in records.values())),
    )


def run():
    start = time.time()
    motors = [m for m in read(OUT / "motors.json") if "rejected" not in m]
    with ProcessPoolExecutor(max_workers=4) as pool:
        for item in pool.map(batch, [(m, b) for m in motors for b in BUSES]):
            print(round(time.time() - start, 2), item, flush=True)


if __name__ == "__main__":
    run()
