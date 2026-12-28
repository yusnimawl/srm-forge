"""Replay published cluster comparisons using compact zero-offset field records."""

import csv

import numpy as np

from .r48.replay import compare, expected
from .r48.run import (
    BASE,
    OUT,
    PLAN,
    chart,
    digest,
    freeze,
    placed,
    read,
    require,
    score,
    sha,
    startup,
)

DEST = BASE / "m01-r48"


def audit():
    r0 = read(BASE / "m01-r40/result-50.json")
    model = chart(
        startup(), np.array(r0["snapshots"][-1]["amps"]), [q for q, _ in placed()]
    )
    records = read(DEST / "validation.json")
    checks = []
    for q, item in zip(freeze(model), records, strict=True):
        require(
            item["id"] == digest(q) and item["digest"] == digest(item["data"]),
            "field hash",
        )
        raw = item["data"]
        c = score({**PLAN, "mesh": [1248, 94231, 188247, 2496]}, q, raw, raw["mesh"])
        require(c["verdict"] == "pass", "field")
        checks.append(
            {
                "probe": q["label"],
                "theta": q["theta"],
                "seconds": item["elapsed_s"],
                **c["checks"],
            }
        )
    with (DEST / "checks.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=checks[0], lineterminator="\n")
        w.writeheader()
        w.writerows(checks)
    for ns in [100, 50]:
        row = read(DEST / f"result-{ns}.json")
        r = row["data"]
        require(row["digest"] == digest(r), "replay hash")
        prior = read(BASE / f"m01-r40/result-{ns}.json")["snapshots"][-1]["gates"]
        edges = []
        for sample in r["samples"]:
            t = sample["ns"]
            ex, _ = expected(np.array(sample["duty"]), t, prior)
            edges.extend(ex)
            for tick, j, g in r["effective"]:
                if t <= tick < t + 50000:
                    prior[j] = g
        errors = compare([tuple(e) for e in r["effective"]], edges, ns)
        require(
            max(errors) <= 100
            and r["max_distance_a"] <= 1.27
            and abs(r["balance_w"]) <= 5,
            "replay",
        )
        print(
            ns,
            round(max(errors), 3),
            round(r["max_distance_a"], 4),
            round(r["converted_j"] / 0.00105, 3),
        )


def export():
    from shutil import copyfile

    from .r48.run import persist

    folder = OUT / "block-00"
    for f in [
        *folder.glob("rejected*.json"),
        *folder.glob("result-*.json"),
        folder / "frozen.json",
    ]:
        copyfile(f, DEST / f.name)
    for a in range(1, 4):
        r = read(OUT / f"attempt-{a:03}" / "receipt.json")
        r["permit"].pop("root")
        persist(DEST / f"attempt-{a}.json", r)
    persist(
        DEST / "validation.json",
        [read(folder / (q["label"] + ".json")) for q in read(folder / "frozen.json")],
    )
    cluster = []
    for ns in [100, 50]:
        p = folder / f"trace-{ns}.npz"
        require(
            sha(p) == read(folder / f"result-{ns}.json")["data"]["basis_sha"], "trace"
        )
        with np.load(p) as z:
            for t in [2018000, 2025000]:
                j = np.searchsorted(z["ns"], t)
                require(z["ns"][j] == t, "sample")
                cluster.append(
                    {
                        "ns": int(t),
                        "step_ns": ns,
                        "distance_a": float(z["distance_a"][j]),
                        "amps": z["amps"][j],
                        "flux": z["flux"][j],
                        "torque_nm": z["nm"][j],
                    }
                )
    persist(DEST / "cluster.json", cluster)


if __name__ == "__main__":
    audit()
