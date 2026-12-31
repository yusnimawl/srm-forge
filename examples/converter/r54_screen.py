"""Command sensitivity on fixed current samples. No alternate magnetic trajectory."""

from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .r48.plan import BASE, PITCH, START, read, require, sha
from .r49.report import save
from .r53.control import CTRL, compile_bridge
from .r54.replay import CASE, STOP
from .r54_report import DEST, F, pulses


def options():
    yield "pilot", CASE
    yield "single_no_trip_diagnostic", replace(CASE, comparator=False)
    for limit in (90, 110, 145, 160):
        yield f"trip_{limit}", replace(CASE, limit=limit)
    for k in (-1, 1):
        yield f"both_{k:+d}deg", replace(CASE, on=CASE.on + k, off=CASE.off + k)
        yield f"on_{k:+d}count", replace(CASE, on=CASE.on + k * 360 / 4096)
        yield f"off_{k:+d}count", replace(CASE, off=CASE.off + k * 360 / 4096)
    yield (
        "encoder_1024",
        replace(CASE, counts=1024, on=CASE.on - 540 / 4096, off=CASE.off - 540 / 4096),
    )


def gates(lib, dt, i, c):
    # Separate diagnostic inputs. The registered pilot remains immutable.
    require(
        c in dict(options()).values()
        and dt in (50, 100)
        and i.shape == (STOP // dt, 4)
        and i.min() >= 0
        and i.max() <= 170,
        "screen",
    )
    g = np.empty(i.shape, np.uint8)
    lib(
        len(i),
        dt,
        0,
        np.ascontiguousarray(i),
        np.array(list(asdict(c).values()), float),
        np.zeros(12),
        g,
        np.full(i.shape, np.nan),
    )
    return g


def events(t, dt):
    """Sample the same physical angle for every occurrence, including wrap."""
    ideal = read(BASE / "m01-r53/ideal.json")["paths"]["720"]
    time = t["ns"]
    for k in range(4):
        for n in range(4):
            r = {"dt": dt, "phase": "ABCD"[k], "pitch": n}
            for key in ["on", "off"]:
                x = (n + k / 4 + CTRL[key + "_deg"] / 60) * PITCH
                require(time[0] < x < time[-1], "angle")
                for name, unit, scale in [("flux", "mwb", 1000), ("amps", "a", 1)]:
                    r[f"{key}_{unit}"] = np.interp(x, time, t[name][:, k]) * scale
                    r[f"ideal_{key}_{unit}"] = ideal[
                        ("start" if key == "on" else "end") + "_" + unit
                    ][k]
            yield r


def screen(lib, t, dt):
    time = t["ns"] - dt
    for name, c in options():
        g = gates(lib, dt, t["prior_amps"], c)
        if name == "pilot":
            require(np.array_equal(g, t["gates"]), "bridge")
        v = np.array([-297.0, -2.0, 0.0, 293.0])[g]
        p = pulses(v[START // dt :], dt)
        q = [x for x in p if x["last"]]
        width = []
        for k in range(4):
            for j in range(1, 4):
                window = (time >= (j + k / 4) * PITCH) & (
                    time < (j + 1 + k / 4) * PITCH
                )
                # Only the excitation part is needed. The last off-edge is in the trace.
                z = time[window & (g[:, k] == 3)]
                require(len(z) and z[-1] < STOP - dt, "support")
                width.append(len(z) * dt * 0.001)
        yield {
            "case": name,
            "dt": dt,
            "counts": c.counts,
            "limit_a": c.limit if c.comparator else "",
            "on_deg": c.on,
            "off_deg": c.off,
            "positive_us": np.mean(width),
            "on_mwb": np.mean([r["on_mwb"] for r in q]),
            "abs_deficit_mwb": np.mean([abs(r["deficit_mwb"]) for r in q]),
            "changed_phase_steps": np.count_nonzero(g != t["gates"]),
            "freewheel_phase_steps": np.count_nonzero(g == 1),
        }


def run():
    rows = []
    samples = []
    with TemporaryDirectory() as d:
        lib = compile_bridge(Path(d))
        for dt in (100, 50):
            p = F / str(STOP) / f"trace-{dt}.npz"
            require(
                sha(p) == read(F / "pilot-00" / f"{STOP}-{dt}.json")["trace"], "trace"
            )
            with np.load(p) as z:
                t = {k: z[k] for k in ["ns", "prior_amps", "amps", "flux", "gates"]}
            rows.extend(screen(lib, t, dt))
            samples.extend(events(t, dt))
    save(DEST / "screen.csv", rows)
    save(DEST / "angles.csv", samples)


if __name__ == "__main__":
    run()
