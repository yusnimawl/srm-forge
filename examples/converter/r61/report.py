"""Export accepted 135 A blocks separately from the rejected comparison."""

import shutil

import numpy as np

from ..r49.report import save
from ..r60.report import export
from .grazing import TARGET
from .run import BASE, DEST, FOLDER, checked, digest, read, require


def report():
    d = BASE / "m01-r61"
    with checked():
        export(DEST, d, FOLDER / "higher-17", 135)
    for name in (
        "higher-17",
        "trip-18",
        "grazing-19",
        "ledger135-20",
        "split-21",
        "pending-22",
    ):
        source = FOLDER / name
        shutil.copyfile(source / "receipt.json", d / (name + ".json"))
        for f in source.glob("rejected-*.json"):
            shutil.copyfile(f, d / (name + "-" + f.name))
    for name in ("ledger.csv", "iron.csv", "coverage.json"):
        shutil.copyfile(FOLDER / "ledger135-20" / name, d / name)
    for name in (
        "approach-50.csv",
        "approach-100.csv",
        "comparison.json",
        "split.json",
        "offsets.csv",
    ):
        shutil.copyfile(FOLDER / "pending-22" / name, d / name)
    probes = []
    for dt in (50, 100):
        for file in sorted((TARGET / f"pending-{dt}").rglob("frozen.json")):
            for p in read(file):
                k = p["label"]
                z = read(file.parent / f"{k}.json")
                score = read(file.parent / f"{k}-check.json")
                require(
                    digest(z["data"]) == z["digest"]
                    and digest(p) == z["id"]
                    and score["prediction_sha256"]
                    == digest(p["prediction"])
                    == p["sha256"],
                    "probes",
                )
                probes.append(
                    {
                        "step": dt,
                        "id": z["id"],
                        "verdict": score["verdict"],
                        **score["checks"],
                    }
                )
    save(d / "split-checks.csv", probes)
    print(len(probes), sum(p["verdict"] != "pass" for p in probes))
    old = read(BASE / "m01-r60/windows.json")[-1]
    new = read(d / "windows.json")[0]
    require(old["end"] == new["end"], "comparison")
    for k in ("fine", "coarse"):
        print(
            k,
            new[k]["powers_w"]["converted_torque"]
            - old[k]["powers_w"]["converted_torque"],
        )
    # The slope below describes measured buildup only.
    waves = read(d / "windows.json")
    for k in ("fine", "coarse"):
        x = np.array([max(w[k]["phase"]["peak_a"]) for w in waves])
        print(k, x, np.diff(x), np.diff(x)[1:] / np.diff(x)[:-1])


if __name__ == "__main__":
    report()
