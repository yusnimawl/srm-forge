"""Serial static references for a fixed plan including spatial refinements."""

import fcntl
import multiprocessing as mp
import os
import resource
import sys
import time
from pathlib import Path

from ..r5.field import geometry, point, score, setup
from ..r5.plan import BASE, START
from ..r5.run import (
    ROOT,
    digest,
    git,
    persist,
    provenance,
    read,
    require,
    resources,
    sha,
)
from .plan import HERE, PARENT, generate

PLAN = read(HERE / "plan.json")
OUT = ROOT / "runs/m01-r6"


def authorize(h, commit):
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "no test dispatch",
    )
    require(
        h["scope"] == "M01 only"
        and h["start"] == START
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
        and h["cost_s"] + PLAN["budget_s"] <= 9000,
        "authorization or case budget",
    )


def worker(pipe, hold, commit):
    authorize(read(hold), commit)
    require(
        git("rev-parse", "HEAD") == commit and not git("status", "--porcelain"), "drift"
    )
    from srmcore.mesh import build_machine_mesh

    ctx = setup(PLAN)
    ref = ctx[1]
    grid = 1248
    for j, q in enumerate(PLAN["states"]):
        require(pipe.recv() == digest(q), "dispatch")
        authorize(read(hold), commit)
        log = read(OUT / "ledger.json")
        require(
            len(log) == j + 1
            and log[-1]["id"] == digest(q)
            and log[-1]["status"] == "reserved"
            and all(x["status"] == "saved" for x in log[:-1]),
            "order",
        )
        if grid != q["grid"]:
            grid = q["grid"]
            settings = ref.mesh.model_copy(
                update={
                    "scale": PLAN["scale_mesh"][str(grid)],
                    "airgap_circumferential_divisions": grid,
                }
            )
            finer = ref.model_copy(update={"mesh": settings})
            ctx = build_machine_mesh(finer), finer, ctx[2]
        m = geometry(ctx[0], q["theta"])
        require(
            m["theta"] == q["theta"]
            and m["size"][0] == grid
            and m["size"][-1] == 2 * grid,
            "mesh",
        )
        authorize(read(hold), commit)
        pipe.send((m, point(ctx, q)))


def batch(root, plan, request, check, clock=time.monotonic):
    require(
        not any(
            (root / n).exists() for n in ("ledger.json", "status.json", "receipt.json")
        ),
        "no restart",
    )
    start = clock()
    state = {"stop": "interrupted"}
    persist(root / "status.json", state)
    log = []

    def guard():
        check()
        require(clock() - start < plan["budget_s"], "batch cap")

    try:
        require(
            len(plan["states"]) == plan["attempts"]
            and len({q["label"] for q in plan["states"]}) == plan["attempts"],
            "states",
        )
        for q in plan["states"]:
            guard()
            require(digest(q["prediction"]) == q["sha256"], "prediction")
            name = q["label"]
            row = {
                "label": name,
                "id": digest(q),
                "status": "reserved",
                "start_s": clock() - start,
            }
            log.append(row)
            persist(root / "ledger.json", log)
            try:
                guard()
                m, r = request(q, guard)
                f = root / (name + ".json")
                persist(f, r)
                row["raw"] = sha(f)
                guard()
                require(
                    m["size"][0] == q["grid"]
                    and m["band_min_deg"] >= 5
                    and m["band_min_m2"] > 0,
                    "mesh",
                )
                c = score({**plan, "mesh": m["size"]}, q, read(f), m)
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
            field_s=clock() - start,
            attempts=len(log),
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
        and git("rev-parse", "HEAD^") == PARENT
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and not git("status", "--porcelain"),
        "identity",
    )
    require(
        provenance()["versions"] == PLAN["versions"]
        and digest(generate()) == digest(PLAN),
        "plan drift",
    )
    prev = ROOT / "runs/m01-r5"
    with resources(OUT) as monitor, (prev / "run.lock").open() as old:
        fcntl.flock(old, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check():
            monitor()
            require(not (prev / "pause").exists(), "pause")
            authorize(read(hold), commit)

        ctx = mp.get_context("spawn")
        parent, side = ctx.Pipe()
        child = ctx.Process(target=worker, args=(side, hold, commit))

        def request(q, guard):
            if child.pid is None:
                child.start()
                side.close()
            parent.send(digest(q))
            while not parent.poll(0.1):
                guard()
                require(child.is_alive(), "worker stopped")
            return parent.recv()

        require(not (OUT / "receipt.json").exists(), "already spent")
        try:
            batch(OUT, PLAN, request, check)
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
