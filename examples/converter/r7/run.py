"""Serial static references for a fixed plan including spatial refinements."""

import fcntl
import multiprocessing as mp
import os
import resource
import sys
from pathlib import Path

from ..r5.field import geometry, point, setup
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
from ..r6.run import batch
from .plan import HERE, PARENT, generate

PLAN = read(HERE / "plan.json")
OUT = ROOT / "runs/m01-r7"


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
                    "preset": PLAN["preset"][str(grid)],
                    "scale": PLAN["scale_mesh"][str(grid)],
                    "airgap_circumferential_divisions": grid,
                }
            )
            variant = ref.model_copy(update={"mesh": settings})
            ctx = build_machine_mesh(variant), variant, ctx[2]
        m = geometry(ctx[0], q["theta"])
        require(
            m["theta"] == q["theta"]
            and m["size"][0] == grid
            and m["size"][-1] == 2 * grid,
            "mesh",
        )
        authorize(read(hold), commit)
        pipe.send((m, point(ctx, q)))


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
    other = ROOT / "runs/m01-r6"
    with (
        resources(OUT) as monitor,
        (prev / "run.lock").open() as old,
        (other / "run.lock").open() as old6,
    ):
        fcntl.flock(old6, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(old, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check():
            monitor()
            require(not any((r / "pause").exists() for r in (prev, other)), "pause")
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
