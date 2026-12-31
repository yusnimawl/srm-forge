"""Settled-window audit and device currents with exact fractional endpoints."""

import csv

import numpy as np

from ..r48.plan import BASE, digest, persist, read, require
from ..r49.report import save
from ..r54_report import compare
from ..r56.run import within
from ..r57.run import FOLDER, PITCH, START, end_ns
from ..r57_loss import verified_trace

DEST = BASE / "m01-r59"
LOSS = FOLDER / "loss-09"


def audit():
    data = [read(LOSS / f"pair-{j}.json") for j in (111, 147)]
    devices = []
    rows = []
    for k, dt in (("fine", 50), ("coarse", 100)):
        t = verified_trace(end_ns(147), dt)
        for j, w in zip([111, 147], data, strict=True):
            s = w[k]
            a, b = START + (j - 36) * PITCH, START + j * PITCH
            bins = len(
                {int(((START + n * PITCH) % 50000) // 2500) for n in range(j - 36, j)}
            )
            require(bins == 20 and all(s["checks"].values()), "coverage")
            index = slice(
                np.searchsorted(t["ns"], a, side="right"),
                np.searchsorted(t["ns"], b) + 1,
            )
            right = t["ns"][index]
            interval = np.minimum(right, b) - np.maximum(right - dt, a)
            g = t["gates"][index]
            sign = (g == 3).astype(int) - (g == 0).astype(int)

            def link(key, index=index, sign=sign, t=t):
                return (t[key][index] * sign).sum(axis=1)

            x, y = link("prior_amps"), link("amps")
            end = y.copy()
            x += np.clip((a - right + dt) / dt, 0, 1) * (y - x)
            end[-1] = y[-1] + ((b - right[-1]) / dt) * (y[-1] - x[-1])
            mean = (interval @ ((x + end) / 2)) / (b - a)
            sq = (interval @ ((x * x + x * end + end * end) / 3)) / (b - a)
            require(abs(mean * 295 - s["powers_w"]["net_input"]) < 1e-5, "link")
            rows.append(
                dict(
                    through=j,
                    dt=dt,
                    bins=bins,
                    mean_a=mean,
                    rms_a=np.sqrt(sq),
                    capacitor_rms_a=np.sqrt(sq - mean**2),
                    esr_w_per_mohm=(sq - mean**2) * 0.001,
                    **s["powers_w"],
                    closure_w=s["closure_w"]["total"],
                    timing_ns=s["gates"]["max_delay_ns"],
                )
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
    drift = {k: compare(data[0][k], data[1][k]) for k in ("fine", "coarse")}
    drift.update(
        {str(j): v["difference"] for j, v in zip([111, 147], data, strict=True)}
    )
    require(all(within(z) for z in drift.values()), "drift")
    persist(DEST / "settled.json", {"windows": data, "drift": drift})
    save(DEST / "devices.csv", devices)
    save(DEST / "power.csv", rows)
    print(
        max(d["rms_a"] for d in devices if d["device"] in "UL"),
        max(d["peak_a"] for d in devices if d["device"] in "UL"),
    )
    print(rows[1])


def checks():
    ref = FOLDER / "refine-11"
    persist(DEST / "refinement.json", read(ref / "comparison.json"))
    for name in ["batch-06", "batch-07", "audit-10", "refine-11", "screen-12"]:
        persist(DEST / f"{name}.json", read(FOLDER / name / "receipt.json"))
    (DEST / "gradient.csv").write_bytes(
        (FOLDER / "screen-12/gradient.csv").read_bytes()
    )
    rows = []
    for folder in [
        FOLDER / "audit-10",
        *(FOLDER / "refine" / str(j) for j in range(142, 148)),
    ]:
        for f in folder.rglob("frozen.json"):
            for q in read(f):
                r = read(f.parent / (q["label"] + "-check.json"))
                require(
                    digest(q["prediction"]) == q["sha256"] == r["prediction_sha256"],
                    "evidence",
                )
                rows.append(
                    {
                        "path": str(f.parent.relative_to(FOLDER)),
                        "label": q["label"],
                        "selection": " / ".join(q.get("selection", [])),
                        "state": q["sha256"],
                        "verdict": r["verdict"],
                        **r["checks"],
                    }
                )
    save(DEST / "additional-checks.csv", rows)
    print(
        len(rows),
        sum(r["verdict"] != "pass" for r in rows),
        max(r["torque_equivalent_w"] for r in rows),
    )
    with (DEST / "iron.csv").open() as f:
        z = [
            q
            for q in csv.DictReader(f)
            if q["through"] == "147" and q["samples"] == "128"
        ]
    print(
        "high share",
        sum(float(q["high_share"]) * float(q["iron_w"]) for q in z)
        / sum(float(q["iron_w"]) for q in z),
    )


if __name__ == "__main__":
    checks()
    audit()
