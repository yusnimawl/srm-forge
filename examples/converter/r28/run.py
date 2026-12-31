"""One guarded bridge cycle for field placement. No settling or acceptance."""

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
from ..static_batch import authorize, git, provenance, resources
from . import plan
from .field import sample
from .plan import (
    HERE,
    OUT,
    PARENT,
    PLAN,
    PREVIOUS,
    ROOT,
    SEED,
    cut,
    digest,
    gate_schedule,
    generate,
    persist,
    read,
    require,
    sha,
    target,
)


def verify(r):
    physical = r["physical"]
    i = np.array(r["amps"])
    active = i > 0
    H = np.array(physical["h"])
    g = np.array(r["psi"]) + r["extra"] * i - r["target"]
    h = H[np.ix_(active, active)]
    require(
        np.all((i >= 0) & (i <= PLAN["peak_guard_a"]))
        and active.any()
        and np.array_equal(active, r["active"])
        and np.min(g) >= -1e-13
        and np.max(abs(g[active])) < 1e-12
        and np.max(abs(g - r["gap"])) < 1e-13
        and np.max(abs(np.subtract(r["psi"], physical["psi"]))) < 1e-11,
        "complementarity",
    )
    require(
        np.max(abs(H - H.T)) <= 1e-11
        and np.linalg.eigvalsh(H).min() > 1e-6
        and np.array_equal(r["conducting"], h)
        and np.linalg.eigvalsh(h).min() > 1e-6
        and min(r["pivots"]) > 1e-6
        and np.allclose(
            r["pivots"], np.diag(np.linalg.cholesky(h)) ** 2, rtol=1e-12, atol=1e-14
        ),
        "incremental",
    )
    require(
        r["field_residual"] <= 1e-8
        and r["delta"] <= 1e-8
        and min(physical["energy"], physical["coenergy"]) >= 0
        and abs(physical["energy"] + physical["coenergy"] - i @ physical["psi"])
        <= PLAN["identity_j"],
        "identity",
    )


def worker(hold, commit, start):
    authorize(plan, read(hold), commit)
    require(
        version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and sha(Path(cholesky.__file__)) == PLAN["cholesky"]["source"],
        "kernel",
    )
    require(sha(SEED) == PLAN["seed"], "warm start")
    lib = bridge(OUT)
    gates = gate_schedule(lib)
    steps = list(cut(gates, PLAN["max_step_ns"]))
    require(0 < len(steps) <= PLAN["max_attempts"], "attempts")
    persist(OUT / "gates.json", gates)
    with np.load(SEED) as saved:
        a = saved["V"][:, 0].copy()
    state = read(PREVIOUS)["snapshots"][-1]
    prev = {"psi": state["flux"], "amps": state["amps"]}
    log = []
    ctx = setup(PLAN)
    for q in steps:
        authorize(plan, read(hold), commit)
        f = OUT / f"n{q['end']}.json"
        t, extra = target(prev, q)
        diag = {**q, "extra": extra, "target": t}
        log.append(
            {
                "id": digest(diag),
                "end": q["end"],
                "start_s": time.monotonic() - start,
                "status": "reserved",
            }
        )
        persist(OUT / "ledger.json", log)
        try:
            V = sample(ctx, diag, a, diag)
            verify(diag)
            b = f.with_suffix(".npz")
            with b.open("xb") as file:
                np.savez(file, V=V)
            diag["basis_sha"] = sha(b)
            persist(f, diag)
            log[-1].update(status="saved", raw=sha(f), end_s=time.monotonic() - start)
            persist(OUT / "ledger.json", log)
            prev = diag
            a = V[:, 0]
        except Exception as err:
            persist(OUT / "rejected.json", {**diag, "reason": str(err)})
            raise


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
    prior = [ROOT / f"runs/m01-r{n}" for n in range(5, 28)]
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
