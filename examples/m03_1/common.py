"""Shared M03.1 archive conventions. The service checkout is read-only."""

import csv
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = Path(os.environ.get("BASE", ROOT))
OLD = BASE / "runs/lattepanda-capability"
CACHE = ROOT / "runs/m03-1"
OUT = ROOT / "docs/validation/m03-1"
D = ROOT / "docs/validation/drive-lab/feasibility"
PIN = "f99b9089be38dbb0eca7356d68b1d9e53f167263"
M01 = "55b91661fc36d63e02c84731a9471dee4c974710"
TOTAL = 21600


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".partial")
    with tmp.open("w") as f:
        json.dump(obj, f, sort_keys=True, allow_nan=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(p)


def save(p, rows):
    rows = list(rows)
    tmp = p.with_suffix(".partial")
    with tmp.open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(p)


def table(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def batch():
    folder = Path(os.environ["M03_BATCH"])
    require(
        folder.parent == CACHE
        and read(folder / "reservation.json")
        == read(CACHE / "ledger.json")["receipts"][-1]
        and read(folder / "reservation.json")["status"] == "reserved",
        "permit",
    )
    return folder
