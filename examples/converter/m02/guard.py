"""Single-worker resource interlock with a cumulative, fail-closed M02 ledger."""

import contextlib
import fcntl
import multiprocessing as mp
import os
import resource
import shutil
import sys
import time
from pathlib import Path

from ..static_batch import git, resources
from .plan import CACHE, MAIN, OUT, PIN, PLAN, ROOT, TOTAL, persist, read, require, sha


def capacity(spent, budget):
    require(0 <= spent and 0 < budget <= 8500 and spent + budget <= TOTAL, "M02 budget")


def extra_locks(root):
    # resources() already holds the r1 through r4 locks on this process.
    held = {f"m01-r{n}" for n in range(1, 5)}
    return sorted(p for p in root.glob("m01-r*") if p.name not in held)


def run_guarded(label, budget, worker, *args):
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "tests cannot dispatch",
    )
    hold = Path(os.environ["M02_HOLD"])
    a = read(hold)
    commit = git("rev-parse", "HEAD")
    plan = read(OUT / "plan.json")
    require(
        a["active"]
        and a["scope"] == "M02 only"
        and not a.get("pause")
        and a["commit"] == commit
        and a["plan"] == sha(OUT / "plan.json")
        and a["label"] == label
        and a["budget"] == budget
        and a["args"] == list(args)
        and a["ceiling"] == TOTAL == plan["ceiling_s"]
        and git("branch", "--show-current") == "codex/m02-receiving-point"
        and git("merge-base", commit, MAIN) == MAIN
        and plan["reviewed"] == PIN
        and not git("status", "--porcelain")
        and PLAN["radius_a"] == 1.27
        and plan["case"] == PLAN["case"]
        and all(q["status"] in {"stopped", "complete"} for q in a["receipts"]),
        "permit",
    )
    capacity(a["spent"], budget)
    CACHE.mkdir(exist_ok=True)
    with resources(CACHE) as check, contextlib.ExitStack() as stack:
        prior = extra_locks(ROOT / "runs")
        for p in prior:
            if (p / "run.lock").exists():
                fd = stack.enter_context((p / "run.lock").open())
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def safe():
            check()
            require(
                read(hold) == a
                and not any((p / "pause").exists() for p in prior)
                and shutil.disk_usage(CACHE).free >= 60_000_000_000,
                "pause or reserve",
            )

        safe()
        path = CACHE / label
        path.mkdir()
        start = time.monotonic()
        rec = {
            "label": label,
            "commit": commit,
            "args": args,
            "base": a["spent"],
            "cap": budget,
            "status": "reserved",
        }
        a["active"] = False
        a["spent"] += budget
        a["receipts"].append(rec)
        # Normalize tuples exactly as the persisted ledger.
        rec["args"] = list(args)
        persist(hold, a)
        persist(path / "reservation.json", rec)
        child = mp.get_context("spawn").Process(target=worker, args=(path, *args))
        child.start()
        ok = False
        try:
            while child.is_alive():
                safe()
                require(time.monotonic() - start < budget - 5, "budget")
                child.join(0.25)
            safe()
            require(
                child.exitcode == 0 and git("rev-parse", "HEAD") == commit, "worker"
            )
            ok = True
        finally:
            if child.is_alive():
                child.terminate()
                child.join(2)
                if child.is_alive():
                    child.kill()
                    child.join()
            require(a == read(hold), "reservation changed")
            elapsed = round(time.monotonic() - start + 0.01, 2)
            rec.update(
                seconds=elapsed,
                peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                status="complete" if ok else "stopped",
            )
            a["spent"] = rec["base"] + elapsed
            persist(path / "receipt.json", rec)
            persist(hold, a)
            print(rec, flush=True)
