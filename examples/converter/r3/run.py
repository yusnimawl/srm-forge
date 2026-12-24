"""Fixed M01-r3 offline evaluator. Its only data source is checked-in numerical evidence."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import resource
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np

from .model import PITCH, Potential, coefficients
from .reproduce import (
    BASE,
    OLD,
    REVIEWED,
    ROOT,
    archived,
    read,
    reproduce,
    require,
    sha,
)
from .validate import Audit, sample

HERE = Path(__file__).parent


def encode(x):
    return (
        json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":"), default=lambda a: a.tolist())
        + "\n"
    )


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(encode(value))
    tmp.replace(path)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def files():
    return {p.name: sha(p) for p in sorted([*HERE.glob("*.py"), HERE / "plan.json"])}


def identity():
    return {
        "code": files(),
        "executable": sha(Path(sys.executable)),
        "python": sys.version,
        "numpy": np.__version__,
        "manifest": sha(OLD / "manifest.json"),
        "reference": sha(BASE / "m01/manifest.json"),
    }


def permission(hold, root):
    auth = read(hold)
    require(
        auth["id"] == "M01-r3"
        and auth["reviewed"] == REVIEWED
        and auth["status"] == "SAVED ONLY"
        and Path(auth["root"]) == root,
        "M01-r3 authorization or review hold",
    )
    return auth


@contextlib.contextmanager
def guards(hold, root, auth):
    service = Path(os.environ["BASE"])
    prior = [ROOT / "runs" / n for n in ("map1", "shift-14708", "h-18961p8-phase", "m01-r1", "m01-r2")]
    prior.append(service / "runs/drive-lab/block-a-aa93e75")
    sensor = next(
        f.parent / "temp"
        for f in Path("/sys/class/thermal").glob("thermal_zone*/type")
        if f.read_text().strip() == "x86_pkg_temp"
    )
    counters = list(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/thermal_throttle/package_throttle_count"))

    def count():
        return sum(int(f.read_text()) for f in counters)

    initial = count()
    start = time.monotonic()
    with contextlib.ExitStack() as stack:
        for p in prior:
            h = stack.enter_context((p / ("lock" if p.name == "m01-r1" else "run.lock")).open())
            fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check():
            require(permission(hold, root) == auth, "authorization changed")
            require(not any((p / "pause").exists() for p in [root, *prior]), "owner pause")
            free = int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
            require(free >= 5000000 and shutil.disk_usage(root).free >= 60e9, "resource pause")
            require(
                time.monotonic() - start < 300 and int(sensor.read_text()) < 96000 and count() == initial,
                "thermal or time pause",
            )
            with contextlib.closing(
                sqlite3.connect((service / "srmweb.db").as_uri() + "?mode=ro", uri=True)
            ) as db:
                require(
                    not db.execute(
                        "SELECT 1 FROM jobs WHERE status IN ('running','queued') LIMIT 1"
                    ).fetchone(),
                    "live job",
                )

        check()
        yield check


def register(root):
    plan = read(HERE / "plan.json")
    require(plan["reviewed"] == REVIEWED and plan["manifest"] == sha(OLD / "manifest.json"), "base drift")
    fields, reg = archived()
    old = read(OLD / "identity.json")["plan"]
    require(all(plan[k] == old[k] for k in ("rpm", "motor", "reference_hz", "loaded_v")), "operating point")
    data = coefficients(fields, reg["loaded"])
    save(root / "reproduction.json", reproduce(fields))
    save(root / "coefficients.json", data)
    spacings = np.concatenate([np.diff([k["q"] for k in r["knots"]]) for r in data])
    steps = np.diff([r["tick"] for r in data] + [208])
    freeze = {
        "identity": identity(),
        "plan": plan,
        "limits": old["limits"],
        "coefficients": sha(root / "coefficients.json"),
        "reproduction": sha(root / "reproduction.json"),
        "projected_spacing_a": [min(spacings), max(spacings)],
        "angle_spacing_ticks": [min(steps), max(steps)],
        "condition_max": max(np.linalg.cond(k["h"]) for r in data for k in r["knots"]),
    }
    save(root / "freeze.json", freeze)


def score(root, guard):
    f = read(root / "freeze.json")
    require(
        f["identity"] == identity()
        and f["coefficients"] == sha(root / "coefficients.json")
        and f["reproduction"] == sha(root / "reproduction.json"),
        "frozen run changed",
    )
    fields, reg = archived()
    model = Potential(read(root / "coefficients.json"))
    audit = Audit(model, f["plan"], f["limits"])
    output = {"id": "M01-r3", "freeze": sha(root / "freeze.json"), "blind_reference_count": 0}
    R = read(BASE / "m01/manifest.json")["winding"]["resistance"]
    output["off"] = [audit.off(ns, R, guard) for ns in f["plan"]["off_ns"]]
    for group, points in [("loaded", reg["loaded"]), ("calibration", fields), ("regression", reg["known"])]:
        guard()
        rows = []
        for j, q in enumerate(points):
            label = q.get("label", f"{group}-{j}")
            i = np.asarray(q["amps"])
            s = audit.check(label, q["tick"], i, q)
            rows.append({"label": label, "tick": q["tick"], "amps": i, **s})
        output[group] = rows
    output["segments"] = []
    for a, b in zip(fields[::2], fields[1::2], strict=True):
        guard()
        output["segments"].append(audit.segment(a, b))
    # The same interpolation law is exercised at every angular and longitudinal knot.
    for section in read(root / "coefficients.json"):
        guard()
        tick = section["tick"]
        for j, node in enumerate(section["knots"]):
            audit.boundary(f"tick {tick} knot {j}", tick, np.array(node["i"]), np.array(section["axis"]))
    output.update(
        verdict=audit.verdict(),
        worst=audit.worst,
        misses=sorted(audit.misses),
        unresolved=sorted(audit.unknown),
        point_checks=audit.count,
    )
    guard()
    if output["verdict"] == "pass":
        pred = []
        for q in reg["blind"]:
            s = sample(model, q["tick"] * PITCH / 208, np.array(q["amps"]))
            row = {**q, **s}
            pred.append({"prediction": row, "sha256": digest(row)})
        output["prediction_sha256"] = digest(pred)
        save(root / "predictions.json", pred)
    save(root / "result.json", output)
    return output["verdict"]


def execute(root, hold, stage):
    root = root.resolve()
    started = time.monotonic()
    with (root / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = root / (stage + "-status.json")
        try:
            auth = permission(hold, root)
            require(not receipt.exists(), "existing attempt, review required")
            with guards(hold, root, auth) as guard:
                require(auth["identity"] == digest(identity()), "run identity changed")
                if stage == "register":
                    register(root)
                    outcome = "frozen"
                else:
                    require(auth["freeze"] == sha(root / "freeze.json"), "wrong freeze")
                    outcome = score(root, guard)
            reason = {
                "miss": "invalid model on saved checks",
                "pass": "saved checks only",
                "unresolved": "indeterminate or missing evidence",
                "frozen": "await scoring",
            }[outcome]
        except BaseException as exc:
            reason = f"{type(exc).__name__}: {exc}"
            target = receipt if not receipt.exists() else root / "blocked-status.json"
            save(target, {"status": "unresolved", "stop": reason, "elapsed_s": time.monotonic() - started})
            raise
        save(
            receipt,
            {
                "status": outcome,
                "stop": reason,
                "elapsed_s": time.monotonic() - started,
                "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            },
        )
        print(outcome)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["register", "score"])
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    execute(args.root, Path(os.environ["HOLD"]), args.stage)
