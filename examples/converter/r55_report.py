"""Export the six-pitch extension from hash-checked local traces."""

import csv

import numpy as np

from .r48.plan import BASE, digest, persist, read, require, sha
from .r49.report import save
from .r55.run import ENDS, FOLDER, PITCH, START, pair

DEST = BASE / "m01-r55"


def record(folder, session, end):
    checks = []
    for f in sorted(folder.rglob("frozen.json")):
        for p in read(f):
            k = p["label"]
            z = read(f.parent / f"{k}.json")
            r = read(f.parent / f"{k}-check.json")
            require(
                digest(z["data"]) == z["digest"]
                and digest(p) == z["id"]
                and r["prediction_sha256"] == digest(p["prediction"]) == p["sha256"],
                "field identity",
            )
            checks.append(
                {
                    "end_ns": end,
                    "probe": str(f.parent.relative_to(folder) / k),
                    "angle": p["theta"],
                    "direct": z["digest"],
                    "prediction": p["sha256"],
                    "verdict": r["verdict"],
                    **r["checks"],
                }
            )
    blocks = []
    for dt in (100, 50):
        p = folder / f"trace-{dt}.npz"
        row = read(session / f"{end}-{dt}.json")
        require(
            sha(p) == row["trace"] and all(row["summary"]["checks"].values()),
            "continuation",
        )
        with np.load(p) as z:
            blocks.append(
                {
                    "end_ns": end,
                    "dt": dt,
                    "trace": row["trace"],
                    "peak_a": z["amps"].max(),
                    "radius_a": z["distance_a"].max(),
                    "residual_w": row["summary"]["closure_w"]["total"],
                    "timing_ns": row["summary"]["gates"]["max_delay_ns"],
                }
            )
    return checks, blocks


def stats(t, a, b, j):
    z = pair(t, a, b)
    rows = []
    for key, dt in (("fine", 50), ("coarse", 100)):
        s = z[key]
        x = t[dt]
        phases = []
        for k in range(4):
            n = (b / PITCH - k / 4 - 17.5 / 60) // 1
            angle = (n + k / 4 + 17.5 / 60) * PITCH
            phases.append(1000 * np.interp(angle, x["ns"], x["flux"][:, k]))
        rows.append(
            {
                "pitch": j,
                "dt": dt,
                "start_ns": a,
                "end_ns": b,
                "on_mwb": np.mean(phases),
                "max_switch_a": max(max(s["devices"][k]["peak_a"]) for k in "UL"),
                "max_switch_rms": max(max(s["devices"][k]["rms_a"]) for k in "UL"),
                "density_a_mm2": max(s["phase"]["rms_a"]) / (2 * 3.010992097996321),
                "timing_ns": s["gates"]["max_delay_ns"],
                "balance_w": s["closure_w"]["total"],
                **s["powers_w"],
                **z["difference"],
            }
        )
    return rows


def plot(d):
    from matplotlib import pyplot as plt

    with (d / "pitches.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if r["dt"] == "50"]
    x = [int(r["pitch"]) for r in rows]
    fig, axs = plt.subplots(3, 1, figsize=(9, 7), sharex=True, layout="constrained")
    for ax, (key, scale, target, label) in zip(
        axs,
        [
            ("converted_torque", 0.001, 30, "Conversion (kW)"),
            ("on_mwb", 1, 21.931, "Turn-on linkage (mWb·turn)"),
            ("max_switch_a", 1, 125.29, "Switch peak (A)"),
        ],
        strict=True,
    ):
        ax.plot(x, [float(r[key]) * scale for r in rows], "o-", color="#007254", ms=4)
        ax.axhline(target, ls="--", color="#965021")
        ax.grid(alpha=0.13)
        ax.set_ylabel(label)
    axs[0].set_title("H-7.0   /   295 V   /   18,961.8 rpm     •     50 ns replay")
    axs[2].set_xlabel("Pitch after the 2.425 ms pilot")
    fig.savefig(d / "trend.png", dpi=150)
    plt.close(fig)


def main():
    session = FOLDER / "extension-00"
    DEST.mkdir(exist_ok=True)
    checks = []
    blocks = []
    for n in ENDS:
        a, b = record(FOLDER / str(n), session, n)
        checks.extend(a)
        blocks.extend(b)
    require(
        len(checks) == 342 and all(x["verdict"] == "pass" for x in checks),
        "field count",
    )
    traces = {}
    for dt in (100, 50):
        with np.load(FOLDER / str(ENDS[-1]) / f"trace-{dt}.npz") as z:
            traces[dt] = {k: z[k] for k in z.files}
    pitches = []
    for j in range(1, 7):
        pitches.extend(stats(traces, START + (j - 1) * PITCH, START + j * PITCH, j))
    windows = [pair(traces, START + j * PITCH, START + (j + 3) * PITCH) for j in (0, 3)]
    require(digest(windows) == digest(read(session / "windows.json")), "window drift")
    for name, data in [("pitches", pitches), ("checks", checks), ("blocks", blocks)]:
        save(DEST / (name + ".csv"), data)
    persist(DEST / "windows.json", windows)
    persist(DEST / "receipt.json", read(session / "receipt.json"))
    plot(DEST)


if __name__ == "__main__":
    main()
