"""Read back accepted event blocks and any separate regional loss evaluation."""

import argparse
import shutil

import numpy as np

from .r48.plan import BASE, PITCH, digest, persist, read, require
from .r49.report import save
from .r55_report import plot, record, stats
from .r57.offset import check
from .r57.run import FOLDER, START, pair
from .r57_loss import verified_trace


def export(rev, session, first, loss):
    dest = BASE / f"m01-r{rev}"
    dest.mkdir(exist_ok=True)
    windows = [
        w
        for w in read(session / "windows.json")
        if round((w["end"] - START) / PITCH) >= first
    ]
    blocks = []
    checks = []
    for w in windows:
        folder = FOLDER / str(w["end"])
        a, b = record(folder, folder, w["end"])
        blocks.extend(b)
        checks.extend(a)
    t = {}
    offsets = []
    for dt in (100, 50):
        t[dt] = verified_trace(windows[-1]["end"], dt)
        with np.load(FOLDER / str(windows[-1]["end"]) / f"trace-{dt}.npz") as z:
            offsets.extend(check({**t[dt], "duty": z["duty"]}, dt))
    pitches = []
    for w in windows:
        j = round((w["end"] - START) / PITCH)
        v = pair(t, START + (j - 3) * PITCH, START + j * PITCH)
        require(digest(v) == digest({k: w[k] for k in v}), "group")
        for i in range(j - 2, j + 1):
            pitches.extend(stats(t, START + (i - 1) * PITCH, START + i * PITCH, i))
    for name, rows in [
        ("pitches", pitches),
        ("blocks", blocks),
        ("checks", checks),
        ("offsets", offsets),
    ]:
        save(dest / (name + ".csv"), rows)
    persist(dest / "windows.json", windows)
    persist(dest / "receipt.json", read(session / "receipt.json"))
    if loss:
        for name in ["ledger.csv", "iron.csv", "coverage.json", "receipt.json"]:
            shutil.copyfile(
                loss / name, dest / ("loss-" + name if name == "receipt.json" else name)
            )
    plot(dest)
    print(len(checks), sum(q["verdict"] != "pass" for q in checks))
    for rows, keys in [
        (blocks, ["radius_a", "residual_w", "timing_ns"]),
        (checks, ["flux_wb_turn", "torque_equivalent_w"]),
        (pitches, ["max_switch_a", "max_switch_rms", "density_a_mm2", "on_mwb"]),
    ]:
        print([round(max(abs(float(r[k])) for r in rows), 7) for k in keys])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("revision", type=int)
    p.add_argument("session")
    p.add_argument("first", type=int)
    p.add_argument("--loss")
    args = p.parse_args()
    export(
        args.revision,
        FOLDER / args.session,
        args.first,
        FOLDER / args.loss if args.loss else None,
    )
