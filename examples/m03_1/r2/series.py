"""Stop at the first interruption, skip only hash-verified completions."""

import os
import sys

from ..common import CACHE, read, require, sha
from ..run import main
from .cost import WORK, preflight
from .limits import validate_task


def completed(data):
    seen = set()
    for r in data["receipts"]:
        if r["task"] != "r2.field" or r["status"] != "complete":
            continue
        path = CACHE / r["label"]
        require(
            all(sha(path / k) == v for k, v in r["outputs"].items()), "output drift"
        )
        q = read(path / "point.json")
        require(
            q["task"] == r["experiment"]
            and all(sha(WORK / q["key"] / k) == v for k, v in q["hashes"].items()),
            "raw drift",
        )
        seen.add(q["task"])
    return seen


def series(items):
    for item in items:
        tag, limit = item.split("/")
        cap = int(limit)
        data = read(CACHE / "ledger.json")
        if tag in completed(data):
            continue
        preflight(data, "r2.field", cap)
        validate_task(data["receipts"], tag, cap)
        os.environ["R2_CASE"] = tag
        main("r2.field", cap)


if __name__ == "__main__":
    series(sys.argv[1:])
