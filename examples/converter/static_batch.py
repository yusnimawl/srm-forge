"""Bounded coupled current reach with the r15 mixed derivative capture."""

import fcntl
import multiprocessing as mp
import os
import resource
import sys
from pathlib import Path

from .r5.field import geometry, point, setup
from .r5.plan import BASE, START
from .r5.run import (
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
from .r6.run import batch


def authorize(mod, h, commit):
    HERE, PARENT, PLAN, OUT = mod.HERE, mod.PARENT, mod.PLAN, mod.OUT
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


def worker(module, pipe, hold, commit):
    from importlib import import_module

    mod = import_module(module)
    PLAN, OUT = mod.PLAN, mod.OUT
    authorize(mod, read(hold), commit)
    require(
        git("rev-parse", "HEAD") == commit and not git("status", "--porcelain"), "drift"
    )
    import numpy as np

    ctx = setup(PLAN)
    solver = ctx[2]
    if "cholesky" in PLAN:
        from importlib.metadata import version

        from .r26 import cholesky

        require(
            PLAN["cholesky"]
            == {"cvxopt": version("cvxopt"), "source": sha(Path(cholesky.__file__))},
            "alternate factorization",
        )
        solver = cholesky.adapter()

    class Capture:
        def solve(self, *args, **kwargs):
            if "inverse_control" in PLAN:
                from .r27.flux import invert

                seed, self.recovered = invert(args[0], q["target"], q["extra_h"])
                require(
                    np.max(abs(self.recovered["amps"] - q["amps"]))
                    <= PLAN["inverse_control"]["a"]
                    and np.max(abs(self.recovered["psi"] - q["control"]["psi"]))
                    <= PLAN["inverse_control"]["wb"],
                    "inverse control",
                )
                kwargs["initial"] = seed
            return solver.solve(*args, **kwargs)

        def sensitivity(self, problem, a):
            H = solver.sensitivity(problem, a)
            self.V = np.column_stack((a, H))
            return H

    ctx = ctx[0], ctx[1], Capture()
    grid = 1248
    for j, q in enumerate(PLAN["states"]):
        require(pipe.recv() == digest(q), "dispatch")
        authorize(mod, read(hold), commit)
        log = read(OUT / "ledger.json")
        require(
            len(log) == j + 1
            and log[-1]["id"] == digest(q)
            and log[-1]["status"] == "reserved"
            and all(x["status"] == "saved" for x in log[:-1]),
            "order",
        )
        m = geometry(ctx[0], q["theta"])
        require(
            m["theta"] == q["theta"]
            and m["size"][0] == grid
            and m["size"][-1] == 2 * grid,
            "mesh",
        )
        authorize(mod, read(hold), commit)
        r = point(ctx, q)
        if "inverse_control" in PLAN:
            r["recovered"] = ctx[2].recovered
        f = OUT / (q["label"] + ".npz")
        with f.open("xb") as file:
            np.savez(file, V=ctx[2].V)
        r["basis_sha"] = sha(f)
        from types import SimpleNamespace

        from .r9.reduced import SCALE, Reduced

        _, D = Reduced.band(
            SimpleNamespace(mesh=ctx[0], depth=ctx[1].machine.stack_length, V=ctx[2].V),
            q["theta"],
        )
        require(abs(-0.5 * D[0, 0] - r["vw"]) < 1e-5, "band torque")
        r["mixed"] = -SCALE["k"] * D[1:, 0]
        pipe.send((m, r))


def main(mod):
    HERE, PARENT, PLAN, OUT, generate = (
        mod.HERE,
        mod.PARENT,
        mod.PLAN,
        mod.OUT,
        mod.generate,
    )
    num = int(HERE.name[1:])
    require(
        PLAN["revision"] == f"M01-r{num}" and OUT == ROOT / f"runs/m01-r{num}",
        "revision",
    )
    hold = Path(os.environ["HOLD"])
    commit = git("rev-parse", "HEAD")
    h = read(hold)
    authorize(mod, h, commit)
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
    from contextlib import ExitStack

    prior = [ROOT / f"runs/m01-r{n}" for n in range(5, num)]
    with resources(OUT) as monitor, ExitStack() as stack:
        for p in prior:
            if (p / "run.lock").exists():
                f = stack.enter_context((p / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check():
            monitor()
            require(not any((r / "pause").exists() for r in prior), "pause")
            authorize(mod, read(hold), commit)

        ctx = mp.get_context("spawn")
        parent, side = ctx.Pipe()
        child = ctx.Process(target=worker, args=(mod.__name__, side, hold, commit))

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
