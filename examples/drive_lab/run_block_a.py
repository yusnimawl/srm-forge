"""Reproduce the low-speed comparison from the two existing maps. FE requires an explicit request file."""

import argparse
import json
import shutil
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .block_a import (
    BUSES,
    KEYS,
    MANIFEST,
    ROOT,
    checked,
    inputs,
    run_point,
    screen,
    write_record,
)
from .gate_check import evaluate
from .refine import designs

EVIDENCE = ROOT / "docs/validation/drive-lab/block-a"
MAX_ATTEMPTS = 10
SECONDS = 9000


def restore_plan(plan):
    """Recreate the exact case files from the saved vertices and windings. Do not rebuild maps."""
    spec = json.loads(checked(EVIDENCE / "manifest.json", MANIFEST))
    plan.mkdir(parents=True)
    for filename in ("manifest.json", "run-list.csv"):
        shutil.copyfile(EVIDENCE / filename, plan / filename)
    for key in KEYS:
        case = designs(key)[0]
        item = spec["cases"][key]
        path = plan / item["file"]
        path.write_bytes((case.model_dump_json(indent=2) + "\n").encode())
        checked(path, item["sha256"])


def screen_all(models, path):
    start = time.monotonic()
    rows = [
        {"key": key, **screen(models[key, bus], fraction)}
        for bus in BUSES
        for key in KEYS
        for fraction in (1.0, 0.9)
    ]
    write_record(path, {"elapsed_s": time.monotonic() - start, "rows": rows})


def audit(models, folder):
    request = json.loads((folder / "request.json").read_bytes())
    model = models[request["key"], request["bus"]]
    row, arrays = evaluate(model, folder)
    if row["control"] != request["control"]:
        raise ValueError("request differs from recorded pulse")
    # Stage both files before publishing. A retry after either rename repairs
    # missing, truncated or stale outputs without relying on a completion flag.
    with TemporaryDirectory(dir=folder) as staging:
        staged = Path(staging)
        np.savez_compressed(staged / "dense.npz", **arrays)
        write_record(staged / "audit.json", row)
        for name in ("dense.npz", "audit.json"):
            source, dest = staged / name, folder / name
            if not dest.exists() or dest.read_bytes() != source.read_bytes():
                source.replace(dest)
    return {"attempt": folder.name, "key": request["key"], **row}


def attempts(root):
    folders = sorted(f for f in root.glob("attempt-[0-9][0-9]") if f.is_dir())
    if any(f.name != f"attempt-{index:02}" for index, f in enumerate(folders, 1)):
        raise ValueError("missing attempt directory")
    return folders


def collect(models, root):
    """Keep documented interruptions separate. Missing evidence alone never excuses a skipped run."""
    rows, incomplete = [], []
    for folder in attempts(root):
        note = folder / "interrupted.json"
        if not note.exists():
            if not (folder / "loss.json").is_file():
                raise FileNotFoundError(folder / "loss.json")
            rows.append(audit(models, folder))
            continue
        status = json.loads(note.read_bytes())
        if status["finished"] is not False or (folder / "loss.json").exists():
            raise ValueError("conflicting attempt records")
        request = json.loads((folder / "request.json").read_bytes())
        incomplete.append({"attempt": folder.name, "request": request, "reason": status["reason"]})
    return {"manifest_sha256": MANIFEST, "attempts": rows, "incomplete": incomplete}


def next_folder(root):
    index = len(attempts(root)) + 1
    path = root / f"attempt-{index:02}"
    if index > MAX_ATTEMPTS or path.exists():
        raise ValueError("attempt limit reached or missing records")
    return path


def guard(root, start, db, *, clock=time.time, temperature=None, free=None):
    """A true return requests a pause at the next cancellable solver step."""
    hot = last = None
    counters = list(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/thermal_throttle/package_throttle_count"))

    def count():
        return sum(int(f.read_text()) for f in counters)

    previous = count()

    def cancel():
        nonlocal hot, last, previous
        now = clock()
        if now - start >= SECONDS or (root / "pause").exists():
            return True
        if last is not None and now - last < 1:
            return False
        last = now
        if (free() if free else shutil.disk_usage(root).free) < 60e9:
            return True
        if db is not None:
            with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
                if conn.execute("SELECT 1 FROM jobs WHERE status IN ('running','queued') LIMIT 1").fetchone():
                    return True
        current = count()
        temp = temperature() if temperature else 0
        if temp >= 98 or current > previous:
            hot = now if hot is None else hot
        elif temp < 96:
            hot = None
        previous = current
        return hot is not None and now - hot >= 20

    return cancel


def solve_requests(models, root, items, cancel, workers):
    for item in items:
        if cancel():
            raise RuntimeError("paused before the next attempt")
        model = models[item["key"], item["bus"]]
        folder = next_folder(root)
        folder.mkdir()
        write_record(folder / "request.json", item)
        run_point(model, folder, root / "cache", workers, item["control"], cancel)
        if not (folder / "loss.json").exists():
            raise RuntimeError(f"unsettled attempt {folder.name}")
        row = audit(models, folder)
        print(folder.name, row["gate"], row["shaft_w"])
        if row["gate"] == "unresolved":
            raise RuntimeError("review numerical disagreement before continuing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="separate working directory under runs/")
    parser.add_argument("maps", type=Path, help="directory containing the two original HDF5 maps")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--screen", action="store_true", help="restore cases and screen maps only")
    action.add_argument("--audit", type=Path, help="write an audit of completed attempts to a new JSON file")
    action.add_argument("--solve", type=Path, help="run the named JSON array of controls on the Linux runner")
    parser.add_argument("--workers", type=int, choices=range(1, 8), default=7)
    parser.add_argument("--sensor", type=Path, help="CPU package temperature file in millidegrees C")
    parser.add_argument("--db", type=Path, default=ROOT / "srmweb.db")
    args = parser.parse_args()
    root = args.root
    plan = root / "plan"
    if args.screen:
        root.mkdir(parents=True)
        restore_plan(plan)
    models = inputs(plan, args.maps)
    path = root / "screen.json"
    if args.screen:
        screen_all(models, path)
    elif args.audit:
        write_record(args.audit, collect(models, root))
    else:
        import fcntl

        if not args.sensor:
            parser.error("--solve requires --sensor")
        with (root / "run.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            cancel = guard(
                root, path.stat().st_mtime, args.db, temperature=lambda: int(args.sensor.read_text()) / 1000
            )
            solve_requests(models, root, json.loads(args.solve.read_bytes()), cancel, args.workers)


if __name__ == "__main__":
    main()
