"""Stream independently checked zero-offset blocks. No solver access required."""

import csv

import numpy as np

from ..r48.plan import (
    BASE,
    ENDS,
    OUT,
    PITCH,
    PLAN,
    START,
    digest,
    persist,
    read,
    require,
    sha,
)
from ..r48.windows import measure

DEST = BASE / "m01-r49"


def result(folder, step):
    c = read(folder / "complete.json")
    if c.get("repairs"):
        folder = folder / f"refine-{c['repairs']:02}"
    name = f"result-{step}" + ("-resumed" if c["index"] == 2 and step == 50 else "")
    saved = read(folder / (name + ".json"))
    r = saved["data"]
    require(digest(r) == saved["digest"] == c["hashes"][str(step)], "result hash")
    return folder, r, saved["elapsed_s"]


def stream(step, a, b):
    gates = read(BASE / f"m01-r40/result-{step}.json")["snapshots"][-1]["gates"]
    for j, right in enumerate(ENDS):
        left = START if not j else ENDS[j - 1]
        if left >= b:
            break
        active, r, _ = result(OUT / f"block-{j:02}", step)
        if right > a:
            path = active / f"trace-{step}.npz"
            require(sha(path) == r["basis_sha"], "trace hash")
            with np.load(path) as trace:
                keys = (
                    "ns",
                    "amps",
                    "flux",
                    "nm",
                    "stored_j",
                    "prior_amps",
                    "prior_flux",
                    "prior_nm",
                    "prior_stored_j",
                    "gates",
                    "voltage",
                )
                data = {k: trace[k] for k in keys}
                require(
                    np.max(trace["distance_a"])
                    == r["max_distance_a"]
                    <= PLAN["radius_a"]
                    and trace["ns"][0] == left + step
                    and trace["ns"][-1] == right,
                    "coverage",
                )
                yield {**data, "expected": r["expected"], "prior_gates": gates}
        gates = r["snapshots"][-1]["gates"]


def save(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def evaluate(n, dest):
    a = (4 + 32 * n) * PITCH
    b = a + 32 * PITCH
    data = {}
    for step in [100, 50]:
        v = measure(stream(step, a, b), a, b)
        require(all(v["checks"].values()), "window checks")
        data[str(step)] = v
        print(
            n,
            step,
            round(v["powers_w"]["converted_torque"], 4),
            v["closure_w"],
            [max(v["devices"][k]["rms_a"]) for k in ("U", "L")],
        )
    persist(dest / f"window-{n + 1}.json", data)
    return data


def summaries(data, dest):
    totals = []
    devices = []
    for n, window in enumerate(data, 1):
        for ns, x in window.items():
            totals.append(
                {
                    "window": n,
                    "ns": ns,
                    **x["powers_w"],
                    "balance_W": x["closure_w"]["total"],
                    "max_delay_ns": x["gates"]["max_delay_ns"],
                    **x["torque"],
                }
            )
            for key, d in x["devices"].items():
                for j, phase in enumerate("ABCD"):
                    devices.append(
                        {
                            "window": n,
                            "ns": ns,
                            "phase": phase,
                            "device": key,
                            "peak_A": d["peak_a"][j],
                            "rms_A": d["rms_a"][j],
                            "fraction": d["conduction_s"][j] / x["duration_s"],
                            "conduction_W": d["loss_w"][j],
                        }
                    )
    save(dest / "power.csv", totals)
    save(dest / "devices.csv", devices)


if __name__ == "__main__":
    summaries([read(DEST / "window-1.json")], DEST)
