"""Verify and export the converged windows without replaying FE."""

import csv
import shutil
from unittest.mock import patch

import numpy as np

from ..r49.report import save
from ..r59 import wave
from ..r60.report import trend
from .check import (
    DEST,
    FINE,
    FOLDER,
    LOSS,
    OUT,
    PITCH,
    START,
    compare,
    digest,
    end_ns,
    persist,
    read,
    refine,
    require,
    sha,
    within,
)
from .pack import identity, rebuild


def evidence():
    rows = []
    blocks = []
    audit = FOLDER / "audit-32"
    require(
        read(audit / "failures.json") == []
        and read(audit / "frozen.json") == read(OUT / "freeze.json"),
        "frozen states",
    )
    for j in range(183, 283, 3):
        folder = DEST / str(end_ns(j))
        for dt in (100, 50):
            path = folder / f"trace-{dt}.npz"
            h = identity(path)
            if path.exists():
                require(sha(path) == h, "trace")
            else:
                archive = read(path.with_suffix(".prefix.json"))
                anchor = DEST / str(end_ns(282)) / path.name
                require(
                    archive["sha256"] == h and archive["anchor"] == identity(anchor),
                    "archive",
                )
                rebuild(archive, anchor)
            w = read(folder / f"{end_ns(j)}-{dt}.json")["summary"]
            require(all(w["checks"].values()), "block")
            blocks.append(
                {
                    "through": j,
                    "step_ns": dt,
                    "trace": h,
                    "timing_ns": w["gates"]["max_delay_ns"],
                    "residual_w": w["closure_w"]["total"],
                }
            )
    save(OUT / "blocks.csv", blocks)
    for name, dirs in [
        ("placement", [DEST / str(end_ns(j)) for j in range(183, 283, 3)]),
        ("occupied", [audit]),
        ("refined", [FINE / str(j) for j in range(277, 283)]),
    ]:
        before = len(rows)
        for folder in dirs:
            files = sorted(folder.rglob("frozen.json"))
            require(bool(files), "missing probes")
            for file in files:
                for p in read(file):
                    k = p["label"]
                    z = read(file.parent / f"{k}.json")
                    r = read(file.parent / f"{k}-check.json")
                    require(
                        digest(z["data"]) == z["digest"]
                        and digest(p) == z["id"]
                        and digest(p["prediction"])
                        == p["sha256"]
                        == r["prediction_sha256"],
                        "probe",
                    )
                    rows.append(
                        {
                            "study": name,
                            "path": str(file.parent.relative_to(FOLDER)),
                            "label": k,
                            "prediction": p["sha256"],
                            "direct": z["digest"],
                            "verdict": r["verdict"],
                            **r["checks"],
                        }
                    )
        part = rows[before:]
        print(
            name,
            len(part),
            sum(r["verdict"] != "pass" for r in part),
            max(r["torque_equivalent_w"] for r in part if r["verdict"] == "pass"),
            flush=True,
        )
    save(OUT / "checks.csv", rows)


def copy():
    for j in range(25, 36):
        prefix = (
            "settle150"
            if j <= 30
            else {
                31: "debit150",
                32: "audit",
                33: "fine150",
                34: "fine150",
                35: "risk150",
            }[j]
        )
        receipt = read(FOLDER / f"{prefix}-{j}/receipt.json")
        require(receipt["status"] == ("stopped" if j == 33 else "complete"), "receipt")
        persist(OUT / f"{prefix}-{j}.json", receipt)
    for f in ("peaks.csv", "local.csv"):
        shutil.copyfile(FOLDER / "risk150-35" / f, OUT / f)
    for f in ("ledger.csv", "iron.csv", "coverage.json", "offsets.csv"):
        shutil.copyfile(LOSS / f, OUT / f)
    shutil.copyfile(FOLDER / "fine150-34/comparison.json", OUT / "refinement.json")
    with (OUT / "iron.csv").open() as f:
        high = [
            r
            for r in csv.DictReader(f)
            if r["through"] == "135" and r["samples"] == "128"
        ]
    print(
        "high",
        sum(float(r["high_share"]) * float(r["iron_w"]) for r in high)
        / sum(float(r["iron_w"]) for r in high),
    )


def power():
    data = [read(LOSS / f"pair-{j}.json") for j in (99, 135)]
    devices = []
    rows = []
    groups = read(FOLDER / "settle150-30/windows.json")
    points = []
    for w in groups:
        require(within(w["difference"]), "group grid")
        for k, dt in (("fine", 50), ("coarse", 100)):
            s = w[k]
            points.append(
                {
                    "pitch": round((w["end"] - START) / PITCH),
                    "dt": dt,
                    "max_switch_a": max(max(s["devices"][p]["peak_a"]) for p in "UL"),
                    "max_switch_rms": max(max(s["devices"][p]["rms_a"]) for p in "UL"),
                    **s["powers_w"],
                }
            )
    save(OUT / "groups.csv", points)
    trend(OUT, points, 150)
    drift = {k: compare(data[0][k], data[1][k]) for k in ("fine", "coarse")}
    drift.update(
        {str(j): w["difference"] for j, w in zip([246, 282], data, strict=True)}
    )
    require(all(within(x) for x in drift.values()), "settling")
    persist(OUT / "settled.json", {"windows": data, "drift": drift})
    with patch.object(refine, "FOLDER", DEST):
        for k, dt in (("fine", 50), ("coarse", 100)):
            t = refine.verified(282, dt)
            print(dt, "max distance", t["distance_a"].max(), "peak", t["amps"].max())
            require(t["distance_a"].max() <= 1.27 and t["amps"].max() < 150, "limits")
            for j, w in zip((246, 282), data, strict=True):
                s = w[k]
                a, b = START + (j - 36) * PITCH, START + j * PITCH
                bins = len(
                    {
                        int(((START + n * PITCH) % 50000) // 2500)
                        for n in range(j - 36, j)
                    }
                )
                require(bins == 20 and all(s["checks"].values()), "coverage")
                pos = slice(
                    np.searchsorted(t["ns"], a, side="right"),
                    np.searchsorted(t["ns"], b) + 1,
                )
                right = t["ns"][pos]
                interval = np.minimum(right, b) - np.maximum(right - dt, a)
                g = t["gates"][pos]
                sign = (g == 3).astype(int) - (g == 0).astype(int)
                left = (t["prior_amps"][pos] * sign).sum(1)
                right_i = (t["amps"][pos] * sign).sum(1)
                delta = right_i - left
                x = left + np.clip((a - right + dt) / dt, 0, 1) * delta
                y = right_i + np.minimum(b - right, 0) / dt * delta
                mean = interval @ ((x + y) / 2) / (b - a)
                sq = interval @ ((x * x + x * y + y * y) / 3) / (b - a)
                require(abs(mean * 295 - s["powers_w"]["net_input"]) < 1e-5, "link")
                charge = np.cumsum(interval * ((x + y) / 2 - mean)) * 1e-9
                rows.append(
                    {
                        "through": j,
                        "dt": dt,
                        "bins": bins,
                        "mean_a": mean,
                        "rms_a": np.sqrt(sq),
                        "capacitor_rms_a": np.sqrt(sq - mean**2),
                        "esr_w_per_mohm": (sq - mean**2) * 0.001,
                        "sampled_charge_swing_c": np.ptp(charge),
                        "minimum_a": min(x.min(), y.min()),
                        "maximum_a": max(x.max(), y.max()),
                        **s["powers_w"],
                        "closure_w": s["closure_w"]["total"],
                        "timing_ns": s["gates"]["max_delay_ns"],
                    }
                )
                for key, z in s["devices"].items():
                    for i, p in enumerate("ABCD"):
                        devices.append(
                            {
                                "through": j,
                                "dt": dt,
                                "device": key,
                                "phase": p,
                                "peak_a": z["peak_a"][i],
                                "rms_a": z["rms_a"][i],
                                "fraction": z["conduction_s"][i] / s["duration_s"],
                                "drop_w": z["loss_w"][i],
                            }
                        )
            del t
    save(OUT / "power.csv", rows)
    save(OUT / "devices.csv", devices)
    print(
        "peak/RMS",
        *[
            max(r[key] for r in devices if r["device"] in "UL")
            for key in ("peak_a", "rms_a")
        ],
    )


def waves():
    def load(j, dt):
        return refine.verified(j + 135, dt)

    with (
        patch.object(wave, "verified", load),
        patch.object(wave, "START", START + 135 * PITCH),
        patch.object(wave, "DEST", OUT),
        patch.object(refine, "FOLDER", DEST),
    ):
        wave.record()


if __name__ == "__main__":
    copy()
    power()
    waves()
    evidence()
