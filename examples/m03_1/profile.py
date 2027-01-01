"""Cost prior and compatibility check restricted to published development cases."""

import os
import time
from statistics import median

from .common import CACHE, OLD, D, batch, digest, read, require, sha, table, write

ARCH = OLD / "runs/map1"
WORK = CACHE / "development"
PINNED = "40ce7334404ac379cedd3ed46f9a32a7858b1adb80314471758f13025f199834"


def motors():
    require(sha(ARCH / "checksums.json") == PINNED, "unregistered manifest")
    files = read(ARCH / "checksums.json")["files"]
    for name, expected in files.items():
        if name.startswith("runs/map1/coupled/") or name in {
            "runs/map1/motors.json",
            "runs/map1/coupled.csv",
        }:
            require(sha(OLD / name) == expected, "archive " + name)
    require(table(D / "coupled.csv") == table(ARCH / "coupled.csv"), "public table")
    return {r["id"]: r for r in read(ARCH / "motors.json") if r["id"].endswith("-7.0")}


def setup():
    os.environ["OUT"] = str(WORK)
    from examples.capability import coupled, models

    require(models.OUT == coupled.OUT == WORK, "isolation")
    if (WORK / "plan").exists():
        for name in (ARCH / "plan").iterdir():
            require(sha(name) == sha(WORK / "plan" / name.name), "case setup")
    return models, coupled


def verify():
    data = motors()
    models, coupled = setup()
    base = models.load_models()
    for k, motor in data.items():
        actual = models.describe(base[k[0]], k[0], 6.9999, motor["elastic"])
        require(
            digest(actual) == digest(motor),
            f"motor {k}: "
            + str([field for field in actual if actual[field] != motor[field]]),
        )
    return data, base, coupled


def source(row):
    (folder,) = (ARCH / "coupled").glob("*-" + row["cache"][:10])
    require(read(folder / "request.json")["cache"] == row["cache"], "request")
    return folder


def run(path):
    start = time.monotonic()
    data, base, coupled = verify()
    warm = time.monotonic() - start
    rows = table(D / "coupled.csv")
    costs = [float(r["seconds"]) for r in rows if r["count"] == "52"]
    sample = []
    for r in rows:
        if r["bus"] != "295" or r["rpm"] != "14851.2":
            continue
        t = time.monotonic()
        folder = source(r)
        field = read(folder / "field.json")
        model = coupled.at_point(base[r["id"][0]], data[r["id"]], 295, 14851.2)
        import numpy as np

        with np.load(folder / "field.npz") as arrays:
            seed = coupled.initial(model, arrays["angles"], field["control"])
        require(
            abs(seed.em_nm * coupled.omega(14851.2) - float(r["map_em_w"])) < 1e-5,
            "archive replay",
        )
        sample.append(time.monotonic() - t)
    stats = {
        "archive": PINNED,
        "setup_s": warm,
        "replay_s": sample,
        "past_52_s": [min(costs), median(costs), max(costs)],
        "n": len(costs),
        "registered": {k: digest(v) for k, v in data.items()},
    }
    write(path / "prior.json", stats)
    print(warm, sample, stats["past_52_s"])


if __name__ == "__main__":
    run(batch())
