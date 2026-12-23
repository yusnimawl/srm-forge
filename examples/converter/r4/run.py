"""One-shot, serial M01-r4 runner. No automatic retry or resume."""

import contextlib
import fcntl
import importlib.metadata
import multiprocessing
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from ..r3.reproduce import ROOT
from ..r3.run import encode
from .checks import (
    BASE,
    HEAD,
    HERE,
    LIMITS,
    PITCH,
    PRED,
    R3,
    UNITS,
    angular,
    compare,
    digest,
    read,
    require,
    sha,
    verify,
)

PLAN = read(HERE / "plan.json")
ROOT4 = ROOT / "runs/m01-r4"


def persist(path, obj):
    """Make a reservation durable before the worker sees the request."""
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as f:
        f.write(encode(obj))
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def provenance():
    return {
        "commit": git("rev-parse", "HEAD"),
        "plan": sha(HERE / "plan.json"),
        "files": {p.name: sha(p) for p in sorted(HERE.glob("*.py"))},
        "python": sha(Path(sys.executable)),
        "versions": {p: importlib.metadata.version(p) for p in ("numpy", "scipy", "ngsolve", "gmsh")},
    }


def authorized(auth, prov):
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "tests cannot dispatch fields",
    )
    require(valid_token(auth, prov), "not authorized")


def valid_token(auth, prov):
    return auth == {
        "status": "AUTHORIZED STATIC M01-r4",
        "root": str(ROOT4),
        "reviewed": HEAD,
        "commit": prov["commit"],
        "identity": digest([prov, PLAN]),
        "predictions": PRED,
    }


def check_source():
    require(
        git("branch", "--show-current") == "codex/m01-converter-20khz" and git("rev-parse", "HEAD^") == HEAD,
        "wrong branch or parent",
    )
    require(not git("status", "--porcelain"), "dirty checkout")
    require(
        all(
            f.startswith("examples/converter/r4/")
            or f
            in {"tests/app/test_m01_blind_r4.py", "docs/validation/drive-lab/feasibility/m01-r4/angular.json"}
            for f in git("diff", "--name-only", HEAD).splitlines()
        ),
        "changed source",
    )
    require(
        PLAN["attempt_limit"] == 4 and PLAN["field_budget_s"] == 300 and PLAN["units"] == UNITS,
        "budget or units",
    )
    require(PLAN["limits"] == LIMITS and PLAN["reviewed"] == HEAD and PLAN["predictions"] == PRED, "settings")
    require(
        sha(R3 / "freeze.json") == PLAN["freeze"]
        and sha(BASE / "m01-r2/registration.json") == PLAN["registration"],
        "data",
    )
    require(
        sha(BASE / "m01-r4/angular.json") == PLAN["angular"] and digest(angular()) == PLAN["angular"],
        "angular fixture",
    )
    require(provenance()["versions"] == read(BASE / "m01-r2/identity.json")["versions"], "FE versions")
    items = verify()
    require([p["sha256"] for p in items] == PLAN["ordered_hashes"], "order")
    return items


def worker(pipe, hold, prov):
    authorized(read(hold), prov)
    require(provenance() == prov, "worker drift")
    from ..r2.run import build_machine_mesh, fe_solve, inputs

    motor, result, model, w, _, _ = inputs()
    require(
        motor["case_hash"] == PLAN["case"]
        and motor["motor_hash"] == PLAN["motor"]
        and result["control"] == read(BASE / "m01/manifest.json")["control"],
        "wrong Study H",
    )
    mesh = build_machine_mesh(model.ref)
    require(mesh.settings.band_divisions == 1248 and model.ref.machine.n_phases == 4, "mesh or phases")
    solve = fe_solve(mesh, model.ref, w, workers=1, cache_dir=None)
    for n, q in enumerate(PLAN["states"]):
        if not pipe.recv():
            return
        authorized(read(hold), prov)
        log = read(ROOT4 / "ledger.json")
        require(
            len(log) == n + 1
            and log[n]["state"] == q
            and log[n]["verdict"] == "reserved"
            and all(row["verdict"] == "pass" for row in log[:n]),
            "bad reservation",
        )
        theta = q["tick"] * PITCH / 208
        # stroke_values raises on nonconvergence or missing full-load incremental matrix.
        v = solve(np.array([theta]), np.array([q["amps"]], float), None)
        require(v.angles.shape == (1,) and v.angles[0] == theta, "returned angle")
        pipe.send(
            {
                **q,
                "theta_rad": theta,
                "units": UNITS,
                "converged": True,
                "psi": v.psi[0],
                "h": v.l_inc[0],
                "nm": v.torque[0],
            }
        )


def serial(root, items, request, check, clock=time.monotonic):
    """Request and save one field and its decision before admitting any successor."""
    log = root / "ledger.json"
    require(not log.exists(), "prior attempt, no restart")
    require(len(items) == 4 and [p["sha256"] for p in items] == PLAN["ordered_hashes"], "unregistered input")
    ledger = []
    start = clock()

    def guard():
        check()
        require(clock() - start < 300, "field wall time exhausted")

    for n, (q, item) in enumerate(zip(PLAN["states"], items, strict=True)):
        guard()
        require(
            digest(item["prediction"]) == item["sha256"] and all(item["prediction"][k] == q[k] for k in q),
            "request drift",
        )
        began = clock()
        record = {
            "state": q,
            "prediction_hash": item["sha256"],
            "state_sha256": digest(q),
            "verdict": "reserved",
            "start_s": began - start,
        }
        ledger.append(record)
        persist(log, ledger)
        try:
            guard()
            raw = request(q, guard)
            path = root / (q["label"] + ".json")
            require(raw is not None, "missing field")
            persist(path, raw)
            record["raw_sha256"] = sha(path)
            guard()
            evidence = compare(item, read(path))
            dest = root / (q["label"] + "-check.json")
            persist(dest, evidence)
            record["comparison_sha256"] = sha(dest)
            guard()
            record.update(verdict=evidence["verdict"], stop=evidence["miss"] + evidence["ambiguous"])
        except BaseException as e:
            record.update(verdict="unresolved", stop=f"{type(e).__name__}: {e}")
            raise
        finally:
            record.update(seconds=clock() - began, elapsed_s=clock() - start)
            persist(log, ledger)
        if record["verdict"] != "pass":
            break
    return ledger


def campaign(hold, auth, prov):
    authorized(auth, prov)
    from examples.capability.models import monitor

    root = ROOT4
    prior = [
        ROOT / "runs" / name
        for name in ("map1", "shift-14708", "h-18961p8-phase", "m01-r1", "m01-r2", "m01-r3")
    ]
    prior.append(Path(os.environ["BASE"]) / "runs/drive-lab/block-a-aa93e75")
    require(Path(os.environ["OUT"]) == prior[2], "archive")
    with contextlib.ExitStack() as stack:
        for p in [root, *prior]:
            lock = stack.enter_context(
                (p / ("lock" if p.name == "m01-r1" else "run.lock")).open("a" if p == root else "r")
            )
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not (root / "status.json").exists() and not (root / "ledger.json").exists(), "attempt exists")
        start = time.monotonic()
        status = {"identity": prov, "verdict": "unresolved", "stop": "interrupted", "attempts": 0}
        persist(root / "status.json", status)
        child = None
        try:
            items = check_source()
            interrupted = monitor()
            sensor = next(
                p.parent / "temp"
                for p in Path("/sys/class/thermal").glob("thermal_zone*/type")
                if p.read_text().strip() == "x86_pkg_temp"
            )

            def check():
                authorized(read(hold), prov)
                require(
                    not interrupted()
                    and int(sensor.read_text()) < 96000
                    and not any((p / "pause").exists() for p in [root, *prior]),
                    "pause or resource guard",
                )

            ctx = multiprocessing.get_context("spawn")
            parent, side = ctx.Pipe()
            child = ctx.Process(target=worker, args=(side, hold, prov))

            def request(q, guard):
                if child.pid is None:
                    child.start()
                    side.close()
                guard()
                parent.send(True)
                while not parent.poll(0.1):
                    guard()
                    require(child.is_alive(), "worker stopped")
                return parent.recv()

            rows = serial(root, items, request, check)
            status.update(
                verdict=rows[-1]["verdict"],
                stop="four completed" if rows[-1]["verdict"] == "pass" else rows[-1]["state"]["label"],
            )
        except BaseException as e:
            status["stop"] = f"{type(e).__name__}: {e}"
            raise
        finally:
            if child is not None and child.pid is not None:
                if child.is_alive() and status["verdict"] != "pass":
                    child.terminate()
                child.join(1)
                if child.is_alive():
                    child.kill()
                    child.join()
                parent.close()
            if (root / "ledger.json").exists():
                log = read(root / "ledger.json")
                status.update(attempts=len(log), field_s=log[-1]["elapsed_s"])
            status["wall_s"] = time.monotonic() - start
            persist(root / "status.json", status)


def main():
    hold = Path(os.environ["HOLD"])
    campaign(hold, read(hold), provenance())


if __name__ == "__main__":
    main()
