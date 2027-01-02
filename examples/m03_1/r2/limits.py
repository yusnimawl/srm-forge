"""Preflight within the shared worker lock, before the ledger reserves a field task."""

from ..common import require

PROBES = tuple([f"d{i}" for i in range(8)] + ["r0", "r1"])
FINE = ("f52", "f104")


def validate_task(rows, task, cap):
    require(task in PROBES + FINE, "task")
    dev = task in PROBES
    used = sum(
        r["seconds"]
        for r in rows
        if r["task"] == "r2.field" and (r["experiment"] in PROBES) == dev
    )
    require(used + cap <= (6200 if dev else 3765.790), "line budget")
    require(
        not any(
            r.get("experiment") == task and r["status"] == "complete" for r in rows
        ),
        "already complete",
    )
