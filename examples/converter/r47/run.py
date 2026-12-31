"""One guarded offset block. Validate frozen predictions before switched use."""

import contextlib
import fcntl
import multiprocessing as mp
import os
import resource
import sys
import time
from importlib.metadata import version
from pathlib import Path

import numpy as np

from ..r5.field import geometry, point, score, setup
from ..r5.plan import START as INITIAL
from ..r14.bridge import bridge
from ..r26 import cholesky
from ..r28.field import sample
from ..r28.run import verify
from ..r31.plan import CARRIER, cut, request, schedule
from ..static_batch import git, provenance, resources
from . import plan
from .model import chart, freeze
from .plan import (
    BASE,
    CEILING,
    CFG,
    EXTENSION,
    HERE,
    ON,
    OUT,
    PARENT,
    PLAN,
    PRIOR,
    ROOT,
    START,
    STOP,
    Shifted,
    command,
    digest,
    generate,
    persist,
    prefix,
    read,
    require,
    sha,
)
from .replay import pulse


def authorize(mod, h, commit):
    HERE, PARENT, PLAN, OUT = mod.HERE, mod.PARENT, mod.PLAN, mod.OUT
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "no test dispatch",
    )
    require(
        h["scope"] == "M01 only"
        and h["start"] == INITIAL
        and h["published"] == PARENT
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["case"] == PLAN["case"]
        and h["motor"] == PLAN["motor"]
        and not h["pending"]
        and h["inputs"] == sha(BASE / "m01/manifest.json")
        and h["model"] == PLAN["model"]
        and h["permit"]
        == {
            "commit": commit,
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
            "revision": PLAN["revision"],
        }
        and not h.get("pause")
        and h["extension"] == EXTENSION == PLAN["extension"]
        and not h["queued"]
        and h["cost_s"] == PRIOR
        and h["cost_s"] + PLAN["budget_s"] <= CEILING
        and PLAN["offset"] == 0.5
        and PLAN["radius_a"] == 1.27
        and PLAN["stop_ns"] == 600000
        and PLAN["revision"] == "M01-r47",
        "authorization or case budget",
    )


def worker(hold, commit, start_time):
    authorize(plan, read(hold), commit)
    require(
        version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and sha(Path(cholesky.__file__)) == PLAN["cholesky"]["source"],
        "kernel",
    )
    lib = Shifted(bridge(OUT))
    prev, duty, z = prefix(lib, 50)
    ctx = setup(PLAN)
    fields = []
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
            if q["start"] == START:
                require(
                    q["end"] == ON and not any(q["gates"]) and not any(prev["amps"]),
                    "initial",
                )
                prev = {**prev, "end": ON}
                continue
            require(q["start"] >= ON, "idle")
            require(2 * len(log) + 2 <= PLAN["max_attempts"], "placement count")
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
                fields.append(diag)
                prev = diag
                a = V[:, 0]
            except Exception as err:
                persist(OUT / "rejected.json", {**diag, "reason": str(err)})
                raise
        duty = u
    require(prev["end"] == STOP, "finish")

    model = chart(fields)
    checks = freeze(model)
    require(
        len(checks) == len(fields) and 2 * len(fields) <= PLAN["max_attempts"],
        "coverage",
    )
    path = OUT / "frozen.json"
    persist(path, checks)
    frozen = sha(path)
    independent = ctx[0], ctx[1], cholesky.adapter()
    for q in read(path):
        authorize(plan, read(hold), commit)
        require(
            sha(path) == frozen and digest(q["prediction"]) == q["sha256"], "prediction"
        )
        label = q["label"]
        item = {
            "label": label,
            "id": digest(q),
            "status": "reserved",
            "start_s": time.monotonic() - start_time,
        }
        log.append(item)
        persist(OUT / "ledger.json", log)
        m = geometry(ctx[0], q["theta"])
        require(
            m["size"] == [1248, 94231, 188247, 2496]
            and m["band_min_deg"] >= 5
            and m["band_min_m2"] > 0,
            "mesh",
        )
        r = point(independent, q)
        f = OUT / (label + ".json")
        persist(f, r)
        c = score({**PLAN, "mesh": m["size"]}, q, read(f), m)
        g = OUT / (label + "-check.json")
        persist(g, c)
        item.update(
            status="saved",
            raw=sha(f),
            comparison=sha(g),
            model=c["verdict"],
            end_s=time.monotonic() - start_time,
        )
        persist(OUT / "ledger.json", log)
    require(
        sha(path) == frozen and all(x.get("model", "pass") == "pass" for x in log),
        "independent comparison",
    )

    def check():
        authorize(plan, read(hold), commit)

    for ns in PLAN["grids"]:
        check()
        item = {
            "step_ns": ns,
            "start_s": time.monotonic() - start_time,
            "status": "reserved",
        }
        log.append(item)
        persist(OUT / "ledger.json", log)
        f = OUT / f"result-{ns}.json"
        result, trace = pulse(
            ns,
            lib,
            model,
            PLAN,
            check,
            lambda diag: persist(OUT / "rejected.json", diag),
        )
        b = OUT / f"trace-{ns}.npz"
        with b.open("xb") as handle:
            np.savez(handle, **{k: np.array([r[k] for r in trace]) for k in trace[0]})
        persist(f, {**result, "basis_sha": sha(b)})
        item.update(status="saved", raw=sha(f), end_s=time.monotonic() - start_time)
        persist(OUT / "ledger.json", log)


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
    prior = [ROOT / f"runs/m01-r{n}" for n in range(5, 47)]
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
