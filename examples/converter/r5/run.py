"""Bounded M01 static experiment. One writer, a single serial worker and no retry."""

import contextlib
import fcntl
import multiprocessing as mp
import os
import resource
import sys
import time
from pathlib import Path

from ..r3.reproduce import ROOT
from ..r4.run import git, persist, provenance
from .field import geometry, point, score, setup
from .plan import BASE, HERE, START, digest, generate, read, require, sha

PLAN = read(HERE / "plan.json")
OUT = ROOT / "runs/m01-r5"


def authorize(h, commit):
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "tests cannot launch",
    )
    require(
        h["scope"] == "M01 only"
        and h["start"] == START
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["case"] == PLAN["case"]
        and h["motor"] == PLAN["motor"]
        and h["inputs"] == sha(BASE / "m01/manifest.json")
        and h["model"] == sha(BASE / "m01-r3/coefficients.json")
        and not h["pending"]
        and h["permit"]
        == {
            "commit": commit,
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
            "revision": "M01-r5",
        }
        and not h.get("pause"),
        "not authorized",
    )


@contextlib.contextmanager
def resources(root):
    from examples.capability.models import monitor

    paths = [
        ROOT / "runs" / n
        for n in (
            "map1",
            "shift-14708",
            "h-18961p8-phase",
            "m01-r1",
            "m01-r2",
            "m01-r3",
            "m01-r4",
        )
    ]
    paths += [Path(os.environ["BASE"]) / "runs/drive-lab/block-a-aa93e75", root]
    require(
        Path(os.environ["OUT"]) == paths[2]
        and os.sched_getaffinity(0) <= set(range(8, 16)),
        "archive or affinity",
    )
    with contextlib.ExitStack() as stack:
        for p in paths:
            lock = stack.enter_context(
                (p / ("lock" if p.name == "m01-r1" else "run.lock")).open(
                    "a" if p == root else "r"
                )
            )
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stop = monitor()
        temp = next(
            p.parent / "temp"
            for p in Path("/sys/class/thermal").glob("thermal_zone*/type")
            if p.read_text().strip() == "x86_pkg_temp"
        )

        def check():
            require(
                not stop()
                and int(temp.read_text()) < 96000
                and not any((p / "pause").exists() for p in paths),
                "resource or pause",
            )

        check()
        yield check


def worker(pipe, hold, commit):
    authorize(read(hold), commit)
    require(
        git("rev-parse", "HEAD") == commit and not git("status", "--porcelain"), "drift"
    )
    ctx = setup(PLAN)
    meshes = {q["label"]: geometry(ctx[0], q["theta"]) for q in PLAN["states"]}
    pipe.send(meshes)
    for j, q in enumerate(PLAN["states"]):
        require(pipe.recv() == digest(q), "request")
        authorize(read(hold), commit)
        log = read(OUT / "ledger.json")
        require(
            len(log) == j + 1
            and log[j]["id"] == digest(q)
            and log[j]["status"] == "reserved"
            and all(x["status"] == "saved" for x in log[:j]),
            "reservation",
        )
        pipe.send(point(ctx, q))


def serial(root, plan, check, prepare, request, clock=time.monotonic):
    require(
        not (root / "status.json").exists() and not (root / "ledger.json").exists(),
        "prior batch",
    )
    log = []
    start = clock()
    state = {"stop": "interrupted", "attempts": 0}
    persist(root / "status.json", state)

    def guard():
        check()
        require(clock() - start < plan["budget_s"], "field cap")

    try:
        require(
            len(plan["states"]) == plan["attempts"] == 6 and plan["budget_s"] == 300,
            "budget",
        )
        guard()
        meshes = prepare(guard)
        persist(root / "mesh.json", meshes)
        for q in plan["states"]:
            m = meshes[q["label"]]
            require(
                m["size"] == plan["mesh"]
                and m["theta"] == q["theta"]
                and m["band_min_deg"] >= 5
                and m["band_min_m2"] > 0,
                "mesh preflight",
            )
            require(digest(q["prediction"]) == q["sha256"], "hash")
        for q in plan["states"]:
            guard()
            name = q["label"]
            row = {
                "label": name,
                "id": digest(q),
                "start_s": clock() - start,
                "status": "reserved",
            }
            log.append(row)
            persist(root / "ledger.json", log)
            try:
                guard()
                r = request(q, guard)
                f = root / (name + ".json")
                persist(f, r)
                row["raw"] = sha(f)
                guard()
                c = score(plan, q, read(f), meshes[name])
                dst = root / (name + "-check.json")
                persist(dst, c)
                guard()
                row.update(status="saved", comparison=sha(dst), model=c["verdict"])
            except BaseException:
                row["status"] = "unresolved"
                raise
            finally:
                row["end_s"] = clock() - start
                persist(root / "ledger.json", log)
        state["stop"] = "completed"
    except BaseException as e:
        state["stop"] = f"{type(e).__name__} {e}"
        raise
    finally:
        state.update(
            attempts=len(log),
            field_s=clock() - start,
            unused=[q["label"] for q in plan["states"][len(log) :]],
        )
        persist(root / "status.json", state)


def main():
    hold = Path(os.environ["HOLD"])
    commit = git("rev-parse", "HEAD")
    h = read(hold)
    authorize(h, commit)
    require(
        sha(Path(h["brief"])) == h["mandate"]
        and git("rev-parse", "HEAD^") == START
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and not git("status", "--porcelain"),
        "identity",
    )
    require(
        provenance()["versions"] == PLAN["versions"]
        and digest(generate()) == digest(PLAN),
        "plan drift",
    )
    with resources(OUT) as monitor:

        def check():
            monitor()
            authorize(read(hold), commit)

        ctx = mp.get_context("spawn")
        parent, side = ctx.Pipe()
        child = ctx.Process(target=worker, args=(side, hold, commit))

        def receive(guard):
            while not parent.poll(0.1):
                guard()
                require(child.is_alive(), "worker failed")
            return parent.recv()

        def prepare(guard):
            child.start()
            side.close()
            return receive(guard)

        def request(q, guard):
            parent.send(digest(q))
            return receive(guard)

        require(not (OUT / "receipt.json").exists(), "already spent")
        try:
            serial(OUT, PLAN, check, prepare, request)
        finally:
            if child.pid:
                child.join(0.2)
                if child.is_alive():
                    child.terminate()
                    child.join(1)
                if child.is_alive():
                    child.kill()
                    child.join()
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
