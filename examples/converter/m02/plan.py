"""Pin the reviewed M01 baseline and independently audit the 295 V receiving point."""

import csv
import itertools
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from ..r48.plan import BASE, PLAN, ROOT, persist, read, require, sha
from ..r49.report import save
from ..r62.run import CASE as R63

HERE = Path(__file__).parent
OUT = BASE / "m02"
CACHE = ROOT / "runs/m02"
PIN = "55b91661fc36d63e02c84731a9471dee4c974710"
MAIN = "46b0213ff7646123f8824a69743cb39fc6139d09"
RPM = 14851.2
OMEGA = RPM * np.pi / 30
PITCH = 1e10 / RPM
ORIGINAL = ROOT / "runs/map1"
REF = ORIGINAL / "coupled/H-7.0-295-14851.2-227d1b3b6a"
WINDOWS = (90, 150, 210)
TOTAL = 115000


def bins(a, b):
    return len({int((i * PITCH) % 50000 // 2500) for i in range(a, b)})


def audit():
    checks = read(ORIGINAL / "checksums.json")["files"]
    files = [
        REF / name
        for name in (
            "field.json",
            "loss.json",
            "result.json",
            "field.npz",
            "dense.npz",
            "request.json",
        )
    ]
    for f in files:
        require(sha(f) == checks[str(f.relative_to(ROOT))], "archive drift")
    r = read(REF / "result.json")
    motor = next(x for x in read(BASE / "motors.json") if x.get("id") == "H-7.0")
    w = read(BASE / "m01/manifest.json")["winding"]
    require(
        all(motor[k] == v for k, v in w.items())
        and motor["motor_hash"] == PLAN["motor"]
        and motor["case_hash"] == PLAN["case"]
        and sha(BASE / "motors.json") == sha(ORIGINAL / "motors.json"),
        "physical motor",
    )
    require(
        r["id"] == motor["id"]
        and r["rpm"] == RPM
        and r["bus"] == 295
        and r["settled"]
        and r["valid"],
        "operating point",
    )
    with (BASE / "coupled.csv").open() as f:
        (row,) = [x for x in csv.DictReader(f) if x["cache"] == r["cache"]]
    loss = r["mechanical_w"] + r["iron_w"] * (1 + r["cut_edge_rel"][1])
    with np.load(REF / "field.npz") as field:
        torque = field["torque"]
        require(len(torque) == 52 and r["count"] == len(torque), "field")
        field_w = torque.mean() * OMEGA
    power = [field_w]
    with np.load(REF / "dense.npz") as z:
        for n in (360, 720):
            i, v, psi, end = [
                z[f"{key}_{n}"] for key in ("amps", "applied_v", "psi", "end_psi")
            ]
            delta = np.diff(np.vstack((psi, end)), axis=0)
            require(
                np.max(abs(delta - (v - w["resistance"] * i) * (PITCH * 1e-9 / n)))
                < 1e-10,
                "KVL",
            )
            power.append(
                np.sum(delta * (i + np.roll(i, -1, axis=0)) / 2) / (PITCH * 1e-9)
            )
            require(abs(power[-1] - r[f"steps{n}"]["loop_w"]) < 1, "loop")
    require(np.ptp(power) <= 50, "reference agreement")
    require(abs(min(power) - loss - float(row["worst_cut_shaft_w"])) < 1, "ledger")
    return {
        "id": r["id"],
        "rpm": RPM,
        "loaded_v": 295,
        "motor": w,
        "ordered_estimates": ["field", "loop360", "loop720"],
        "gross_w": power,
        "shaft_adjusted_w": np.array(power) - loss,
        "drag_w": r["mechanical_w"],
        "iron_w": r["iron_w"],
        "cut_w": r["iron_w"] * r["cut_edge_rel"][1],
        "ideal_control": r["control"],
        "beyond_fit": r["beyond_fit"],
        "cache": r["cache"],
        "files": {f.name: sha(f) for f in files},
    }


def controls():
    # Use the archived ideal winding voltages as a volt-second target only.
    with np.load(REF / "dense.npz") as f:
        v = f["applied_v_720"]
        mode = f["mode_720"]
    # For continuous conduction, setting the cycle mean equal to Ri requires
    # 293*d -297*(1-d) = Ri. Do not count open-circuit emf as a commanded rail.
    phase = v.mean(axis=0)
    continuous = (mode != 2).all(axis=0)
    require(continuous.sum() == 2, "continuous phases")
    target = (297 + phase[continuous].mean()) * 60 / 590
    base = read(REF / "field.json")["control"]
    rows = []
    for shift in range(-2, 3):
        for extra in range(-2, 3):
            on = base["on_deg"] + shift * 360 / 4096
            width = target + extra * 360 / 4096
            cfg = replace(
                R63,
                rpm=RPM,
                on=on - 180 / 4096 - RPM * 6 * 600e-9,
                off=on + width - 180 / 4096 - RPM * 6 * 200e-9,
            )
            times = np.arange(24)[:, None] * 15 + np.array([cfg.on, cfg.off])
            actual = np.ceil(times * 4096 / 360) * 360 / 4096 + RPM * 6 * np.array(
                [600e-9, 200e-9]
            )
            mean_width = np.diff(actual, axis=1).mean()
            mean_on = (actual[:, 0] - np.arange(24) * 15).mean()
            score = (mean_width - target) ** 2 + (mean_on - base["on_deg"]) ** 2
            rows.append(
                {
                    "on": cfg.on,
                    "off": cfg.off,
                    "mean_on": mean_on,
                    "mean_width": mean_width,
                    "target_width": target,
                    "error_deg2": score,
                    "continuous_mean_v": 590 * mean_width / 60 - 297,
                }
            )
    return sorted(rows, key=lambda r: r["error_deg2"])


def register():
    baseline = read(BASE / "m01-r63/manifest.json")
    require(
        all(sha(BASE / "m01-r63" / k) == v for k, v in baseline["artifacts"].items()),
        "r63 evidence",
    )
    require(all(sha(ROOT / k) == v for k, v in baseline["code"].items()), "r63 code")
    require(
        all(bins(a, b) == 20 for a, b in itertools.pairwise(WINDOWS)),
        "clock",
    )
    ref = audit()
    ranking = controls()
    row = ranking[0]
    case = replace(R63, rpm=RPM, on=row["on"], off=row["off"])
    persist(OUT / "reference.json", ref)
    save(OUT / "candidates.csv", ranking)
    plan = {
        "reviewed": PIN,
        "merged": MAIN,
        "reference": sha(OUT / "reference.json"),
        "candidates": sha(OUT / "candidates.csv"),
        "m01": sha(BASE / "m01-r63/manifest.json"),
        "r63_controller": asdict(R63),
        "control": asdict(case),
        "windows": WINDOWS,
        "pilot": 6,
        "ceiling_s": TOTAL,
        "batch_s": 8500,
        "pilot_s": 3900,
        "radius_a": 1.27,
        "bus_v": 295,
        "case": PLAN["case"],
        "plan_code": sha(Path(__file__)),
    }
    persist(OUT / "plan.json", plan)
    print(ref["shaft_adjusted_w"], row)


if __name__ == "__main__":
    require(not (OUT / "plan.json").exists(), "frozen")
    register()
