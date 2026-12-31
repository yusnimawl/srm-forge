"""Serial zero-state calibration. No diode or energized command."""

import contextlib
import fcntl
import multiprocessing as mp
import os
import resource
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ..r9.reduced import Reduced
from ..r10.run import (
    ROOT,
    digest,
    git,
    persist,
    point,
    provenance,
    read,
    require,
    resources,
    setup,
    sha,
)
from .patch import reduce_zero
from .plan import BASE, HERE, PARENT, generate

PLAN = read(HERE / "plan.json")
OUT = ROOT / "runs/m01-r12"


def authorize(h, commit):
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "tests prohibited",
    )
    require(
        h["scope"] == "M01 only"
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["published"] == PARENT
        and not h["pending"]
        and not h.get("pause")
        and h["case"] == PLAN["case"]
        and h["motor"] == PLAN["motor"]
        and h["model"] == PLAN["model"]
        and h["inputs"] == sha(BASE / "m01/manifest.json")
        and h["cost_s"] + PLAN["budget_s"] <= 9000
        and h["permit"]
        == {
            "commit": commit,
            "plan": sha(HERE / "plan.json"),
            "revision": PLAN["revision"],
            "root": str(OUT),
        },
        "not authorized",
    )


def worker(channel, h, commit):
    authorize(read(h), commit)
    ctx = setup(PLAN)
    solver = ctx[2]

    class Response:
        def solve(self, *args, **kwargs):
            return solver.solve(*args, **kwargs)

        def sensitivity(self, p, a):
            self.V = solver.sensitivity(p, a)
            return self.V

    adapter = Response()
    for j, q in enumerate(PLAN["states"]):
        require(channel.recv() == digest(q), "request")
        authorize(read(h), commit)
        log = read(OUT / "ledger.json")
        require(
            len(log) == j + 1
            and log[-1]["id"] == digest(q)
            and log[-1]["status"] == "reserved"
            and all(r["status"] == "saved" for r in log[:-1]),
            "reservation",
        )
        r = point((*ctx[:2], adapter), q)
        V = adapter.V
        obj = SimpleNamespace(mesh=ctx[0], depth=ctx[1].machine.stack_length, V=V)
        _, D = Reduced.band(obj, q["theta"])
        f = OUT / (q["label"] + ".npz")
        with f.open("xb") as file:
            np.savez(file, V=V)
        r.update(basis_sha=sha(f), D=D)
        channel.send(r)


def main():
    h = Path(os.environ["HOLD"])
    commit = git("rev-parse", "HEAD")
    authorize(read(h), commit)
    require(
        git("rev-parse", "HEAD^") == PARENT
        and not git("status", "--porcelain")
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and digest(generate()) == digest(PLAN)
        and provenance()["versions"] == PLAN["versions"]
        and sha(Path(read(h)["brief"])) == read(h)["mandate"],
        "identity",
    )
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{k}" for k in range(5, 12)]
        for folder in prior:
            if (folder / "run.lock").exists():
                f = stack.enter_context((folder / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = OUT / "receipt.json"
        ledger = OUT / "ledger.json"
        require(not receipt.exists() and not ledger.exists(), "already started")
        start = time.monotonic()

        def check():
            monitor()
            authorize(read(h), commit)
            require(
                not any((p / "pause").exists() for p in prior)
                and time.monotonic() - start < PLAN["budget_s"],
                "interrupted",
            )

        ctx = mp.get_context("spawn")
        parent, side = ctx.Pipe()
        child = ctx.Process(target=worker, args=(side, h, commit))
        log = []
        status = {
            "commit": commit,
            "plan": sha(HERE / "plan.json"),
            "stop": "interrupted",
        }
        persist(receipt, status)
        try:
            for q in PLAN["states"]:
                check()
                entry = {
                    "id": digest(q),
                    "status": "reserved",
                    "start_s": time.monotonic() - start,
                }
                log.append(entry)
                persist(ledger, log)
                if child.pid is None:
                    child.start()
                    side.close()
                check()
                parent.send(digest(q))
                while not parent.poll(0.1):
                    check()
                    require(child.is_alive(), "worker stopped")
                raw = parent.recv()
                file = OUT / (q["label"] + ".json")
                persist(file, raw)
                check()
                r = read(file)
                jet = reduce_zero(q, r, np.array(r["D"]))
                entry.update(
                    status="saved",
                    sha=sha(file),
                    jet=jet,
                    end_s=time.monotonic() - start,
                )
                persist(ledger, log)
            status["stop"] = "completed"
        except BaseException as e:
            status["stop"] = str(e)
            raise
        finally:
            if child.pid:
                child.join(0.25)
                if child.is_alive():
                    child.terminate()
                    child.join(1)
                if child.is_alive():
                    child.kill()
                    child.join()
            status.update(
                attempts=len(log),
                field_s=time.monotonic() - start,
                peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            )
            persist(receipt, status)
            persist(OUT / "status.json", status)


if __name__ == "__main__":
    main()
