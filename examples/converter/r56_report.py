"""Compare exact three-pitch groups and all carrier origins using saved currents."""

import numpy as np

from .r48.plan import BASE, PITCH, digest, persist, read, require
from .r49.report import save
from .r55_report import plot, record, stats
from .r56.run import ENDS, FOLDER, START, pair
from .r57.offset import check


def export(folder, session, ends, rev):
    dest = BASE / f"m01-r{rev}"
    dest.mkdir(exist_ok=True)
    windows = read(session / "windows.json")
    blocks = []
    checks = []
    for stop in ends:
        a, b = record(folder / str(stop), session, stop)
        blocks.extend(b)
        checks.extend(a)
    t = {}
    offsets = []
    for dt in (100, 50):
        with np.load(folder / str(ends[-1]) / f"trace-{dt}.npz") as z:
            t[dt] = {k: z[k] for k in z.files}
        offsets.extend(check(t[dt], dt))
    pitches = []
    for w in windows:
        j = round((w["end"] - START) / PITCH)
        v = pair(t, START + (j - 3) * PITCH, START + j * PITCH)
        require(digest(v) == digest({k: w[k] for k in v}), "window drift")
        for i in range(j - 2, j + 1):
            pitches.extend(stats(t, START + (i - 1) * PITCH, START + i * PITCH, i))
    for name, rows in [
        ("pitches", pitches),
        ("offsets", offsets),
        ("blocks", blocks),
        ("checks", checks),
    ]:
        save(dest / (name + ".csv"), rows)
    persist(dest / "windows.json", windows)
    persist(dest / "receipt.json", read(session / "receipt.json"))
    plot(dest)
    print(len(checks), sum(r["verdict"] != "pass" for r in checks))
    for rows, keys in [
        (blocks, ["radius_a", "residual_w", "timing_ns"]),
        (checks, ["flux_wb_turn", "torque_equivalent_w"]),
        (pitches, ["max_switch_a", "on_mwb", "max_switch_rms", "density_a_mm2"]),
    ]:
        print({k: round(max(abs(q[k]) for q in rows), 7) for k in keys})
    print(
        "last",
        [
            (round(p["converted_torque"], 2), round(p["on_mwb"], 3))
            for p in pitches[-2:]
        ],
    )
    print("gates", sum(z["phase_steps"] for z in offsets))


if __name__ == "__main__":
    export(FOLDER, FOLDER / "batch-00", ENDS, 56)
