"""One bounded worker, with durable reservations and independent validation before use."""

import time

BEGAN = time.monotonic()

import contextlib
import fcntl
import multiprocessing as mp
import os
import resource
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np

from ..r5.field import geometry, point, score, setup
from ..r5.plan import START as ORIGINAL
from ..r14.bridge import bridge
from ..r26 import cholesky
from ..r28.field import sample
from ..r28.run import verify
from ..r31.plan import CARRIER, CFG, command, cut, request, schedule
from ..r39.model import chart as startup
from ..r44.rebuild import rows as placed
from ..r47_retry import dense
from ..static_batch import git, provenance, resources
from .model import chart, freeze
from .plan import (
    BASE,
    ENDS,
    HERE,
    MANDATE,
    OUT,
    PARENT,
    PLAN,
    PRIOR,
    ROOT,
    START,
    digest,
    generate,
    persist,
    read,
    require,
    sha,
)
from .refine import anchor, patch, segment
from .replay import prefix, pulse


def permit(commit, index, through, seconds):
    return {
        "revision": "M01-r48",
        "commit": commit,
        "plan": sha(HERE / "plan.json"),
        "root": str(OUT),
        "sequence": index,
        "through": through,
        "seconds": seconds,
    }


def authorize(h, commit):
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "no test dispatch",
    )
    a = h["permit"]
    require(
        h["scope"] == "M01 only"
        and h["start"] == ORIGINAL
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["case"] == PLAN["case"]
        and h["motor"] == PLAN["motor"]
        and h["inputs"] == sha(BASE / "m01/manifest.json")
        and h["model"] == PLAN["model"]
        and not h.get("pause")
        and not h["queued"]
        and not h["pending"]
        and h["zero_trial"] == PLAN["extension"] == MANDATE
        and PLAN["offset"] == 0
        and PLAN["radius_a"] == 1.27
        and a == permit(commit, a["sequence"], a["through"], a["seconds"])
        and 0 <= a["through"] < len(ENDS)
        and 0 < a["seconds"] <= 8500
        and PRIOR <= h["cost_s"]
        and h["cost_s"] + a["seconds"] <= min(PRIOR + 45000, 180000),
        "authorization or wall budget",
    )


def cell(folder, label, key, work):
    """Keep successful data immutable on recovery, including the request hash."""
    f = folder / (label + ".json")
    transaction = folder / (label + ".spent")
    identity = digest(key)
    if f.exists():
        saved = read(f)
        require(
            saved["id"] == identity
            and read(transaction)["id"] == identity
            and digest(saved["data"]) == saved["digest"],
            "cache drift",
        )
        return saved["data"]
    require(not transaction.exists(), "unresolved reservation " + label)
    start = time.monotonic()
    persist(transaction, {"id": identity, "started": time.time()})
    result = work()
    persist(
        f,
        {
            "id": identity,
            "elapsed_s": time.monotonic() - start,
            "digest": digest(result),
            "data": result,
        },
    )
    return read(f)["data"]


def place(ctx, folder, lib, record, stop, check):
    first, duty, z, _ = prefix(record, 50, lib)
    prev = {"amps": first["amps"], "psi": first["flux"], "end": first["ns"]}
    rows = []
    controls = []
    seed = None
    for start in range(first["ns"], stop, CARRIER):
        i = np.array(prev["amps"])
        u, z, adc = command(start * 1e-9, i, z, CFG)
        gates = schedule(lib, duty, start)
        controls.append(
            {
                "ns": start,
                "amps": i,
                "request": u,
                "adc": adc,
                "integrator": z,
                "gates": gates,
            }
        )
        for q in cut(gates, start, PLAN["max_step_ns"]):
            check()
            require(2 * (len(rows) + 1) <= PLAN["max_attempts"], "placement cap")
            label = f"n{q['end']}"
            key = request(prev, q)
            diag = key.copy()
            if q["end"] - q["start"] > PLAN["warm_ns"]:
                seed = None

            def solve(label=label, diag=diag, seed=seed):
                try:
                    V = sample(ctx, q=diag, initial=seed, diag=diag)
                    verify(diag)
                except ValueError as e:
                    persist(
                        folder / (label + "-error.json"),
                        {"request": diag, "reason": str(e), "warm": seed is not None},
                    )
                    raise
                b = folder / (label + ".npz")
                with b.open("xb") as f:
                    np.savez(f, V=V)
                diag["basis_sha"] = sha(b)
                return diag

            failed = folder / (label + "-error.json")
            if folder.name == "block-03" and label == "n4975200":
                require(
                    digest(key)
                    == read(folder / (label + ".spent"))["id"]
                    == "97a03ecda3e32e6e0b103e2db7bd4752d2296528b741f837f3ef24f00840ede3"
                    and digest(read(folder / "placement-rejection.json"))
                    == digest(key),
                    "failed field",
                )
                if not failed.exists():
                    persist(
                        failed, {"request": key, "reason": "flux solve", "warm": True}
                    )
            if not failed.exists():
                try:
                    prev = cell(folder, label, key, solve)
                except ValueError as exc:
                    if str(exc) != "flux solve" or seed is None:
                        raise
            if failed.exists():
                failure = read(failed)
                require(
                    failure["warm"]
                    and failure["reason"] == "flux solve"
                    and seed is not None
                    and digest(key) == read(folder / (label + ".spent"))["id"],
                    "no alternate seed",
                )
                label += "-cold"
                require(
                    len(list(folder.glob("*.spent"))) + 1 <= PLAN["max_attempts"],
                    "retry count",
                )
                check()

                def retry(label=label, solve=solve, key=key):
                    return solve(label, key.copy(), None)

                prev = cell(folder, label, key, retry)
            verify(prev)
            rows.append(prev)
            b = folder / (label + ".npz")
            require(sha(b) == prev["basis_sha"], "basis")
            with np.load(b) as zfile:
                seed = zfile["V"][:, 0].copy()
        duty = u
    require(prev["end"] == stop, "boundary")
    if (folder / "controls.json").exists():
        require(
            digest(read(folder / "controls.json")) == digest(controls), "control drift"
        )
    else:
        persist(folder / "controls.json", controls)
    return rows


def validate(ctx, folder, probes, check):
    path = folder / "frozen.json"
    if not path.exists():
        persist(path, probes)
    frozen = sha(path)
    require(digest(probes) == digest(read(path)), "predictions")
    failed = []
    independent = ctx[0], ctx[1], cholesky.adapter()
    for q in read(path):
        check()
        require(
            sha(path) == frozen and digest(q["prediction"]) == q["sha256"], "frozen"
        )

        def solve(q=q):
            m = geometry(ctx[0], q["theta"])
            require(
                m["size"] == [1248, 94231, 188247, 2496]
                and m["band_min_deg"] >= 5
                and m["band_min_m2"] > 0,
                "mesh",
            )
            return point(independent, q)

        require(
            len(list(folder.glob("*.spent"))) < PLAN["max_attempts"]
            or (folder / (q["label"] + ".json")).exists(),
            "attempt cap",
        )
        r = cell(folder, q["label"], q, solve)
        c = score({**PLAN, "mesh": [1248, 94231, 188247, 2496]}, q, r, r["mesh"])
        target = folder / (q["label"] + "-check.json")
        if target.exists():
            require(digest(read(target)) == digest(c), "comparison drift")
        else:
            persist(target, c)
        if c["verdict"] != "pass":
            failed.append(q["label"])
    require(sha(path) == frozen, "changed freeze")
    return [q["tick"] * np.pi / 624 for q in probes if q["label"] in failed]


def worker(hold, commit, session):
    h = read(hold)
    authorize(h, commit)
    require(
        version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and sha(Path(cholesky.__file__)) == PLAN["cholesky"]["source"],
        "kernel",
    )

    def check():
        require(read(hold) == h and not (session / "pause").exists(), "interlock")

    lib = bridge(session)
    last = startup()
    require(
        sha(OUT / "block-00/rejected-clock-200.json")
        == "dc984b0491ba3a8ac19f431be089b2b59ae34a06c0d1ce667ccb9f199d7bb2dd",
        "missing coarse rejection",
    )
    records = {
        ns: read(BASE / f"m01-r40/result-{ns}.json") for ns in PLAN["eligible_grids"]
    }
    ctx = setup(PLAN)
    for index, stop in enumerate(ENDS[: h["permit"]["through"] + 1]):
        folder = OUT / f"block-{index:02}"
        folder.mkdir(exist_ok=True)
        start = START if index == 0 else ENDS[index - 1]
        require(
            all(r["snapshots"][-1]["ns"] == start for r in records.values()),
            "grid link",
        )
        visit = time.monotonic()
        check()
        if index == 0:
            rows = [q for q, _ in placed()]
        else:
            rows = place(ctx, folder, lib, records[50], stop, check)
        m = chart(last, np.array(records[50]["snapshots"][-1]["amps"]), rows)
        probes = freeze(m)
        require(
            len(probes) == len(rows) and 2 * len(rows) <= PLAN["max_attempts"],
            "pair count",
        )
        failed = validate(ctx, folder, probes, check)
        active = folder
        for turn in range(13):
            if turn == 0 and failed:
                continue
            if failed:
                require(turn and len(failed) <= 5, "invalid initial probes")
                active = folder / f"refine-{turn:02}"
                active.mkdir(exist_ok=True)
                touched = []
                for slot, theta in enumerate(sorted(failed, reverse=True)):
                    check()
                    j = segment(m, theta)
                    key = anchor(m, j, rows)

                    def midpoint(key=key):
                        diag = key.copy()
                        sample(ctx, q=diag, initial=None, diag=diag)
                        verify(diag)
                        return diag

                    require(
                        len(list(folder.rglob("*.spent"))) + 3 <= PLAN["max_attempts"],
                        "repair budget",
                    )
                    r = cell(active, f"mid-{slot}", key, midpoint)
                    verify(r)
                    touched.extend(m.x[j : j + 2])
                    patch(m, j, r)
                updated = freeze(m)
                probes = [
                    q
                    for j, q in enumerate(updated)
                    if any(
                        a <= m.x[j] and m.x[j + 1] <= b
                        for a, b in zip(touched[::2], touched[1::2], strict=True)
                    )
                ]
                require(len(probes) == len(touched), "refined probes")
                failed = validate(ctx, active, probes, check)
                if failed:
                    continue
            next_records = {}
            for ns in PLAN["eligible_grids"]:
                check()
                f = active / f"result-{ns}.json"
                b = active / f"trace-{ns}.npz"
                prior = records[ns]
                key = {
                    "previous": digest(prior),
                    "grid": ns,
                    "frozen": sha(active / "frozen.json"),
                }

                def solve(ns=ns, b=b, prior=prior, folder=active, m=m, stop=stop):
                    result, trace = pulse(
                        ns,
                        lib,
                        m,
                        PLAN,
                        check,
                        lambda rejected: persist(
                            folder / f"rejected-clock-{ns}.json", rejected
                        ),
                        prior,
                        stop,
                    )
                    with b.open("xb") as file:
                        np.savez(file, **dense(trace))
                    return {**result, "basis_sha": sha(b)}

                name = f.stem
                if turn == 0 and index == 2 and ns == 50:
                    require(
                        read(folder / "result-50.spent")["id"]
                        == digest(key)
                        == "a4448677265c47bab645075e53b6dba3ae8fab7b37d74403a5f8ae3b02b59bd9"
                        and not f.exists(),
                        "interrupted grid",
                    )
                    name = "result-50-resumed"
                failure = active / f"rejected-clock-{ns}.json"
                if not failure.exists():
                    try:
                        next_records[ns] = cell(active, name, key, solve)
                    except ValueError as exc:
                        if str(exc) != "support" or not failure.exists():
                            raise
                if failure.exists():
                    diag = read(failure)
                    require(
                        read(active / (name + ".spent"))["id"] == digest(key)
                        and diag.get("distance_a", 0) > PLAN["radius_a"]
                        and 0 < max(diag["amps"]) <= PLAN["guard_a"]
                        and min(diag["pivots"]) > 1e-6,
                        "not a distance rejection",
                    )
                    failed = [diag["theta"]]
                    break
                require(sha(b) == next_records[ns]["basis_sha"], "trace")
            if not failed:
                records = next_records
                break
        else:
            raise ValueError("repair cap")
        check()
        last = m
        record = {
            "index": index,
            "start": start,
            "stop": stop,
            "probes": len(probes),
            "hashes": {ns: digest(r) for ns, r in records.items()},
            "visit_s": time.monotonic() - visit,
            "repairs": turn,
        }
        done = folder / "complete.json"
        if not done.exists():
            persist(done, record)
        require(
            read(done)["hashes"] == {str(k): v for k, v in record["hashes"].items()},
            "completion",
        )
        persist(session / "progress.json", record)


def main():
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    commit = git("rev-parse", "HEAD")
    authorize(h, commit)
    a = h["permit"]
    require(
        sha(Path(h["brief"])) == h["mandate"]
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and not git("status", "--porcelain")
        and provenance()["versions"] == PLAN["versions"]
        and digest(generate()) == digest(PLAN)
        and git("merge-base", commit, PARENT) == PARENT
        and git("merge-base", commit, h["published"]) == h["published"],
        "drift",
    )
    prior = [ROOT / f"runs/m01-r{n}" for n in range(5, 48)]
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        for p in prior:
            if (p / "run.lock").exists():
                f = stack.enter_context((p / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        session = OUT / f"attempt-{a['sequence']:03}"
        session.mkdir(exist_ok=False)

        def check():
            monitor()
            require(
                not any((p / "pause").exists() for p in prior)
                and read(hold) == h
                and time.monotonic() - BEGAN < a["seconds"] - 4,
                "guard",
            )

        child = mp.get_context("spawn").Process(
            target=worker, args=(hold, commit, session)
        )
        status = {"permit": a, "stop": "interrupted", "base_s": h["cost_s"]}
        persist(session / "receipt.json", status)
        try:
            check()
            child.start()
            while child.is_alive():
                check()
                child.join(0.1)
            check()
            require(child.exitcode == 0, "worker stopped")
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
            status.update(
                elapsed_s=time.monotonic() - BEGAN,
                peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            )
            persist(session / "receipt.json", status)


if __name__ == "__main__":
    main()
