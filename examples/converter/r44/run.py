"""Twenty-one guarded bridge cycles for field placement. No settling or acceptance."""

import contextlib
import fcntl
import multiprocessing as mp
import os
import resource
import time
from importlib.metadata import version
from pathlib import Path

import numpy as np

from ..r5.field import setup
from ..r14.bridge import bridge
from ..r26 import cholesky
from ..r28.field import sample
from ..r28.run import verify
from ..r31.plan import request, schedule
from ..static_batch import authorize, git, provenance, resources
from . import plan
from .plan import (
    CARRIER,
    CFG,
    HERE,
    OUT,
    PARENT,
    PLAN,
    ROOT,
    START,
    STOP,
    command,
    cut,
    digest,
    generate,
    persist,
    prefix,
    read,
    require,
    sha,
)


def worker(hold, commit, start_time):
    authorize(plan, read(hold), commit)
    require(
        version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and sha(Path(cholesky.__file__)) == PLAN["cholesky"]["source"],
        "kernel",
    )
    lib = bridge(OUT)
    prev, duty, z = prefix(lib)
    ctx = setup(PLAN)
    log = []
    schedule_log = []
    a = None
    for start in range(START, STOP, CARRIER):
        require(prev["end"] == start, "sample")
        i = np.array(prev["amps"])
        u, z, adc = command(start * 1e-9, i, z, CFG)
        gates = schedule(lib, duty, start)
        schedule_log.append(
            {
                "ns": start,
                "amps": i,
                "adc": adc,
                "integrator": z,
                "request": u,
                "gates": gates,
            }
        )
        persist(OUT / "gates.json", schedule_log)
        for q in cut(gates, start, PLAN["max_step_ns"]):
            require(len(log) < PLAN["max_attempts"], "placement count")
            authorize(plan, read(hold), commit)
            f = OUT / f"n{q['end']}.json"
            diag = request(prev, q)
            if q["end"] - q["start"] > PLAN["warm_ns"]:
                a = None
            log.append(
                {
                    "id": digest(diag),
                    "end": q["end"],
                    "start_s": time.monotonic() - start_time,
                    "status": "reserved",
                }
            )
            persist(OUT / "ledger.json", log)
            try:
                V = sample(ctx, q=diag, initial=a, diag=diag)
                verify(diag)
                b = f.with_suffix(".npz")
                with b.open("xb") as file:
                    np.savez(file, V=V)
                diag["basis_sha"] = sha(b)
                persist(f, diag)
                log[-1].update(
                    status="saved", raw=sha(f), end_s=time.monotonic() - start_time
                )
                persist(OUT / "ledger.json", log)
                prev = diag
                a = V[:, 0]
            except Exception as err:
                persist(OUT / "rejected.json", {**diag, "reason": str(err)})
                raise
        duty = u
    require(prev["end"] == STOP, "finish")


def main():
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    commit = git("rev-parse", "HEAD")
    authorize(plan, h, commit)
    require(
        sha(Path(h["brief"])) == h["mandate"]
        and git("rev-parse", "HEAD^") == PARENT
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and not git("status", "--porcelain")
        and provenance()["versions"] == PLAN["versions"]
        and digest(generate()) == digest(PLAN),
        "drift",
    )
    prior = [ROOT / f"runs/m01-r{n}" for n in range(5, 44)]
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        for p in prior:
            if (p / "run.lock").exists():
                f = stack.enter_context((p / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not any(OUT.glob("*.json")), "spent")
        start = time.monotonic()

        def check():
            monitor()
            require(
                not any((p / "pause").exists() for p in prior)
                and read(hold) == h
                and time.monotonic() - start < PLAN["budget_s"],
                "guard",
            )

        check()
        child = mp.get_context("spawn").Process(
            target=worker, args=(hold, commit, start)
        )
        status = {"stop": "interrupted"}
        persist(OUT / "status.json", status)
        try:
            child.start()
            while child.is_alive():
                check()
                child.join(0.1)
            check()
            require(child.exitcode == 0, "field placement failed")
            status["stop"] = "completed"
        except BaseException as e:
            status["stop"] = str(e)
            raise
        finally:
            if child.pid and child.is_alive():
                child.terminate()
                child.join(1)
                if child.is_alive():
                    child.kill()
                    child.join()
            status["field_s"] = time.monotonic() - start
            persist(OUT / "status.json", status)
            persist(
                OUT / "receipt.json",
                {
                    "commit": commit,
                    "plan": sha(HERE / "plan.json"),
                    "peak_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                },
            )


if __name__ == "__main__":
    main()
