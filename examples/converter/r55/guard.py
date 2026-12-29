"""One monitored child. Reserve the whole cap first, reconcile only on exit."""

import contextlib
import fcntl
import multiprocessing as mp
import os
import resource
import sys
import time
from pathlib import Path

from ..r48.plan import PLAN, ROOT, persist, read, require, sha
from ..r48.run import BASE, ORIGINAL
from ..static_batch import git, resources

BASELINE = "d2519dfc618ebd02c1bde52c20165e704d155005"
FOLDER = ROOT / "runs/m01-r55"


def guarded(label, budget, work):
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    commit = git("rev-parse", "HEAD")
    d = h["extension55"]
    require(
        "pytest" not in sys.modules
        and "PYTEST_CURRENT_TEST" not in os.environ
        and h["scope"] == "M01 only"
        and h["start"] == ORIGINAL
        and h["case"] == PLAN["case"]
        and h["motor"] == PLAN["motor"]
        and h["model"] == PLAN["model"]
        and h["inputs"] == sha(BASE / "m01/manifest.json")
        and d["mode"] == "compare_clamp"
        and d["offset"] == 0
        and d["stop_ns"] == 5589300
        and all(x["status"] in ("complete", "stopped") for x in d["receipts"])
        and not any(x["status"] == "complete" for x in d["receipts"])
        and h["cost_s"] >= d["prior_s"]
        and not h.get("permit")
        and not h.get("pause")
        and not h["queued"]
        and not h["pending"]
        and h["status"] == "M01 in progress — continuing autonomously"
        and sha(Path(h["brief"])) == h["mandate"]
        and d["base"] == BASELINE
        and d["case"] == PLAN["case"]
        and d["additional_s"] == 2600
        and d["ceiling_s"] == 180000
        and d["prior_s"] == 39868.09267343609
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and git("merge-base", commit, BASELINE) == BASELINE
        and not git("status", "--porcelain")
        and PLAN["radius_a"] == 1.27
        and 0 < budget <= 2600
        and h["cost_s"] + budget <= min(d["prior_s"] + 2600, 180000),
        "authorization",
    )
    prior = [ROOT / f"runs/m01-r{n}" for n in range(5, 55)]
    with resources(FOLDER) as check, contextlib.ExitStack() as stack:
        for p in prior:
            if (p / "run.lock").exists():
                f = stack.enter_context((p / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        session = FOLDER / label
        session.mkdir(exist_ok=False)
        start = time.monotonic()
        record = {
            "batch": label,
            "commit": commit,
            "budget_s": budget,
            "base_s": h["cost_s"],
            "status": "reserved",
        }
        require(
            read(hold) == h and not any((p / "pause").exists() for p in prior),
            "interlock",
        )
        h["cost_s"] += budget
        d["receipts"].append(record)
        persist(hold, h)
        persist(session / "reserved.json", record)
        child = mp.get_context("spawn").Process(target=work, args=(session,))
        child.start()
        ok = False
        try:
            while child.is_alive():
                check()
                require(
                    read(hold) == h
                    and not any((p / "pause").exists() for p in prior)
                    and time.monotonic() - start < budget - 5,
                    "guard",
                )
                child.join(0.1)
            check()
            require(
                child.exitcode == 0 and git("rev-parse", "HEAD") == commit,
                "worker stopped",
            )
            ok = True
        finally:
            if child.is_alive():
                child.terminate()
                child.join(2)
                if child.is_alive():
                    child.kill()
                    child.join()
            require(read(hold) == h, "hold changed, reservation retained")
            elapsed = round(time.monotonic() - start + 0.01, 2)
            record.update(
                seconds=elapsed,
                peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                status="complete" if ok else "stopped",
            )
            h["cost_s"] = record["base_s"] + elapsed
            persist(session / "receipt.json", record)
            persist(hold, h)
            print(record, flush=True)
