"""Read-only report of the one-count trajectory and the strict event recheck."""

import shutil

import numpy as np

from ..r48.plan import BASE, digest, read, require
from ..r49.report import save
from ..r55_report import record, stats
from .edges import checked
from .run import DEST, FOLDER, PITCH, START, end_ns, pair


def trend(target, pitches, limit):
    from matplotlib import pyplot as plt

    rows = [r for r in pitches if r["dt"] == 50]
    fig, axs = plt.subplots(3, 1, figsize=(9, 6), sharex=True, layout="constrained")
    for ax, label, key, unit in zip(
        axs,
        ["Conversion (kW)", "Peak switch (A)", "Stored energy rate (W)"],
        ["converted_torque", "max_switch_a", "stored_change"],
        [1000, 1, 1],
        strict=True,
    ):
        ax.plot(
            [r["pitch"] for r in rows],
            [r[key] / unit for r in rows],
            "o-",
            color="#007254",
            ms=4,
        )
        ax.set_ylabel(label)
        ax.grid(alpha=0.15)
    axs[1].axhline(limit, ls="--", color="#965021")
    axs[0].set_title(
        f"H-7.0   /   295 V   /   18,961.8 rpm   /   {limit:g} A trip   /   50 ns"
    )
    axs[2].set_xlabel("Pitch after 2.425 ms pilot")
    fig.savefig(target / "trend.png", dpi=150)
    plt.close(fig)


def export(source, target, session, limit):
    target.mkdir(exist_ok=True)
    windows = read(session / "windows.json")
    blocks = []
    checks = []
    pitches = []
    for w in windows:
        folder = source / str(w["end"])
        probes, rows = record(folder, folder, w["end"])
        blocks.extend(rows)
        checks.extend(probes)
        j = round((w["end"] - START) / PITCH)
        require(w["end"] == end_ns(j), "clock")
        with (
            np.load(folder / "trace-50.npz") as a,
            np.load(folder / "trace-100.npz") as b,
        ):
            t = {50: dict(a), 100: dict(b)}
            z = pair(t, START + (j - 3) * PITCH, START + j * PITCH)
            require(digest(z) == digest({k: w[k] for k in z}), "window")
            for i in range(j - 2, j + 1):
                for row in stats(t, START + (i - 1) * PITCH, START + i * PITCH, i):
                    row["flux_at_17p5_mwb"] = row.pop("on_mwb")
                    pitches.append(row)
            del t
    for name, rows in [("blocks", blocks), ("checks", checks), ("pitches", pitches)]:
        save(target / (name + ".csv"), rows)
    shutil.copyfile(session / "windows.json", target / "windows.json")
    trend(target, pitches, limit)
    print(len(checks), sum(r["verdict"] != "pass" for r in checks))
    for items, keys in [
        (blocks, ["radius_a", "residual_w", "timing_ns"]),
        (pitches, ["max_switch_a", "max_switch_rms", "density_a_mm2"]),
    ]:
        print({k: max(abs(r[k]) for r in items) for k in keys})


if __name__ == "__main__":
    target = BASE / "m01-r60"
    with checked():
        export(DEST, target, FOLDER / "replay-15", 125.29)
    for batch in ("advance-13", "events-14", "replay-15", "advance-screen-16"):
        src = FOLDER / batch
        shutil.copyfile(src / "receipt.json", target / (batch + ".json"))
        for name in (
            "clamps.csv",
            "offsets.csv",
            "ledger.csv",
            "iron.csv",
            "ties.json",
            "coverage.json",
            "events-100.json",
            "events-50.json",
            "rejected-100.json",
        ):
            if (src / name).exists():
                shutil.copyfile(src / name, target / name)
