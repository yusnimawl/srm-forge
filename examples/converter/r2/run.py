"""Bounded static Study H validation, guarded by an independent M01-r2 authorization."""

import argparse
import contextlib
import fcntl
import hashlib
import importlib.metadata
import json
import multiprocessing
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

from examples.capability.models import monitor
from srmapp.drive.coupled import fe_solve
from srmcore.mesh import build_machine_mesh

from ..m01 import DATA, OUT, inputs, read, require, save, sha
from .checks import assess, freeze, loaded, regressions
from .diagnose import diagnose
from .model import PITCH

HERE = Path(__file__).parent
PLAN = read(HERE / "plan.json")
LIMITS = PLAN["limits"]


def digest(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, allow_nan=False, default=lambda a: a.tolist()).encode()
    ).hexdigest()


def pin(path, data):
    if path.exists():
        require(digest(read(path)) == digest(data), f"identity changed: {path.name}")
    else:
        save(path, data)


def check_hold(hold):
    h = read(hold)
    require(
        (h["id"], h["reviewed"], h["status"], h["budget_s"], h["max_states"])
        == ("M01-r2", PLAN["reviewed"], "STATIC ONLY", 900, 12),
        "M01-r2 hold",
    )
    return h


def registered():
    cal, tests = [], []
    for label, k, a, b, c in PLAN["samples"]:
        for suffix, i in enumerate([a, b]):
            cal.append({"label": f"{label}-{suffix}", "tick": k, "amps": i})
        tests.append({"label": label, "tick": k, "amps": c})
    return cal, tests


def anchors(raw):
    require(np.allclose(raw["angles"], np.arange(52) * PITCH / 52, rtol=0, atol=1e-12), "loaded grid")
    return [
        {"tick": 4 * j, "amps": i, "psi": raw["psi"][j], "nm": raw["torque"][j], "h": raw["l_inc"][j]}
        for j, i in enumerate(raw["currents"])
    ]


def identity():
    sources = [*HERE.glob("*.py"), HERE / "plan.json", HERE.parent / "m01.py", HERE.parent / "field.py"]
    return {
        "python": sys.version,
        "python_sha256": sha(Path(sys.executable)),
        "source": {str(p.relative_to(HERE.parent)): sha(p) for p in sorted(sources)},
        "versions": {k: importlib.metadata.version(k) for k in ("numpy", "ngsolve", "gmsh", "scipy")},
        "plan": PLAN,
        "r1_manifest": sha(DATA / "m01/manifest.json"),
        "engine_base": PLAN["reviewed"],
    }


def worker(pipe):
    """Only the parent can dispatch a single registered state. No pool or automatic retry."""
    _, _, model, w, _, _ = inputs()
    mesh = build_machine_mesh(model.ref)
    require(mesh.settings.band_divisions == 1248, "mesh tick")
    solve = fe_solve(mesh, model.ref, w, workers=1, cache_dir=None)
    pipe.send("ready")
    while (q := pipe.recv()) is not None:
        result = solve(np.array([q["tick"] * PITCH / 208]), np.array([q["amps"]], float), None)
        pipe.send(
            {
                **q,
                "psi": result.psi[0],
                "h": result.l_inc[0],
                "nm": result.torque[0],
                "peak_process_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        )


def eligible(ledger, seconds):
    return (
        len(ledger) < PLAN["max_states"]
        and seconds < PLAN["budget_s"]
        and all(row.get("complete") for row in ledger)
    )


@contextlib.contextmanager
def reader(root, key, check):
    """Reserve each attempt durably. Unfinished reservations require review."""
    log = root / "ledger.json"
    records = read(log) if log.exists() else []
    ctx = multiprocessing.get_context("spawn")
    conn, side = ctx.Pipe()
    child = ctx.Process(target=worker, args=(side,))

    def get(q):
        check()
        path = root / (q["label"] + ".json")
        k = digest([key, q])
        if path.exists():
            require(
                any(t.get("key") == k and t.get("sha") == sha(path) and t.get("complete") for t in records),
                "unverified field",
            )
            return read(path)
        elapsed = sum(t["seconds"] for t in records)
        require(eligible(records, elapsed), "budget or interrupted reservation")
        started = time.monotonic()
        entry = {"label": q["label"], "key": k, "complete": False, "seconds": 0}
        records.append(entry)
        save(log, records)

        def receive():
            while True:
                check()
                if elapsed + time.monotonic() - started >= PLAN["budget_s"]:
                    raise TimeoutError("field budget")
                if conn.poll(0.2):
                    return conn.recv()
                require(child.is_alive(), "field worker stopped")

        try:
            if child.pid is None:
                child.start()
                side.close()
                require(receive() == "ready", "field worker")
            conn.send(q)
            field = receive()
            check()
            require(elapsed + time.monotonic() - started < PLAN["budget_s"], "field budget")
            require(
                field["label"] == q["label"] and field["tick"] == q["tick"] and field["amps"] == q["amps"],
                "field state",
            )
            save(path, field)
            entry.update(complete=True, sha=sha(path))
            return read(path)
        finally:
            entry["seconds"] = time.monotonic() - started
            save(log, records)

    try:
        yield get
    finally:
        if child.is_alive():
            conn.send(None)
            child.join(1)
            if child.is_alive():
                child.terminate()
                child.join()
        conn.close()


def evaluate(root, archive, check):
    ident = identity()
    pin(root / "identity.json", ident)
    check()
    diagnose(archive, root)
    motor, res, _, _, raw, files = inputs()
    require(res["control"] == read(DATA / "m01/manifest.json")["control"], "commands")
    old = anchors(raw)
    known = regressions(read(DATA / "m01/result.json"))
    cal, blind = registered()
    all_states = [*old, *known, *cal, *blind]
    require(len({(p["tick"], tuple(p["amps"])) for p in all_states}) == len(all_states), "duplicate state")
    pin(
        root / "registration.json",
        {"calibration": cal, "blind": blind, "loaded": old, "known": known, "inputs": files},
    )
    key = digest([ident, sha(root / "registration.json")])
    out = {"id": "M01-r2", "key": key, "verdict": "unresolved", "blind": []}

    def record(stage, checks):
        out[stage] = checks
        bad = [s for s in checks if s["verdict"] != "pass"]
        if bad:
            out.update(verdict=bad[0]["verdict"], stop=stage)
        save(root / "result.json", out)
        return not bad

    off, fitted = loaded(old, LIMITS, motor["resistance"])
    if not record("off", off) or not record("loaded", fitted):
        return
    if os.environ.get("CHECKS_ONLY") == "1":
        return
    with reader(root, key, check) as get:
        fields = [get(q) for q in cal]
        coords = [{k: q[k] for k in ("label", "tick", "amps")} for q in known + blind]
        frozen = freeze(fields, coords)
        pin(root / "frozen.json", {"key": key, "calibration": fields, "predictions": frozen})
        out["frozen_sha256"] = sha(root / "frozen.json")

        def compare(q):
            return assess(q["label"], frozen[q["label"]], q, LIMITS)

        if not record("regression", [compare(q) for q in known]):
            return
        for q in blind:
            if not record("blind", out["blind"] + [compare(get(q))]):
                return
        out.update(verdict="pass", stop="static checks complete")
        save(root / "result.json", out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    archive = args.archive.resolve()
    hold = Path(os.environ["HOLD"])
    auth = check_hold(hold)
    require(root == Path(auth["root"]) and archive == root.parent / "m01-r1", "run location")
    require(digest(identity()) == auth["identity"], "revision changed")
    dirs = [
        OUT,
        archive,
        root.parent / "map1",
        root.parent / "shift-14708",
        Path(os.environ["BASE"]) / "runs/drive-lab/block-a-aa93e75",
    ]
    with contextlib.ExitStack() as stack:
        for path in [hold, *(p / ("lock" if p == archive else "run.lock") for p in dirs), root / "run.lock"]:
            handle = stack.enter_context(path.open("a" if path.parent == root else "r"))
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stop = monitor()

        def check():
            require(
                check_hold(hold) == auth
                and not stop()
                and not any((p / "pause").exists() for p in [root, *dirs]),
                "paused",
            )

        check()
        if (root / "result.json").exists():
            require(read(root / "result.json")["verdict"] == "unresolved", "review pending")
        evaluate(root, archive, check)
        print(read(root / "result.json")["verdict"])


if __name__ == "__main__":
    main()
