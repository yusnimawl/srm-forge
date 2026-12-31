"""Replay only. The original placement permit stays spent."""

import contextlib
import fcntl
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

from .r47.run import (
    BASE,
    CEILING,
    EXTENSION,
    HERE,
    INITIAL,
    OUT,
    PARENT,
    PLAN,
    PRIOR,
    ROOT,
    Shifted,
    bridge,
    chart,
    digest,
    freeze,
    generate,
    git,
    persist,
    provenance,
    pulse,
    read,
    require,
    resources,
    score,
    sha,
    verify,
)

PIN = "0afe7397cfb2b8816b7f265f567ffd6f06631d6e"
EVIDENCE = BASE / "m01-r47"
DEST = OUT / "retry"
LIMIT = 60


def recover():
    ledger = read(EVIDENCE / "ledger.json")
    frozen = read(EVIDENCE / "frozen.json")
    require(
        sha(EVIDENCE / "ledger.json")
        == "778e0e5e92d7b605bb4b13f62ea7ca4ae45eaa139fb05f573776c63576c19c40"
        and sha(EVIDENCE / "frozen.json")
        == "e7c973ff119d590ea064d4ff7c8db3ff85281975bf7e4e10ed2579955351eddb",
        "registration",
    )
    fields = []
    for item in ledger[: len(frozen)]:
        f = EVIDENCE / f"n{item['end']}.json"
        require(item["status"] == "saved" and sha(f) == item["raw"], "placement")
        r = read(f)
        verify(r)
        fields.append(r)
    m = chart(fields)
    require(digest(freeze(m)) == digest(frozen), "freeze")
    for item, q in zip(ledger[len(frozen) : -1], frozen, strict=True):
        f = EVIDENCE / (q["label"] + ".json")
        g = EVIDENCE / (q["label"] + "-check.json")
        require(
            sha(f) == item["raw"]
            and item["id"] == digest(q)
            and sha(g) == item["comparison"]
            and item["status"] == "saved",
            "probe",
        )
        raw = read(f)
        c = score({**PLAN, "mesh": [1248, 94231, 188247, 2496]}, q, raw, raw["mesh"])
        require(
            digest(c) == digest(read(g)) and c["verdict"] == "pass", "replay prohibited"
        )
    return m


def dense(trace):
    """Pad variable-size conducting submatrices and pivots without object arrays."""
    data = {
        k: np.array([r[k] for r in trace])
        for k in trace[0]
        if k not in ("conducting", "pivots")
    }
    data["active"] = data["amps"] > 0
    for k, shape in [("conducting", (4, 4)), ("pivots", (4,))]:
        v = np.zeros((len(trace), *shape))
        for a, mask, r in zip(v, data["active"], trace, strict=True):
            a[np.ix_(mask, mask) if a.ndim == 2 else mask] = r[k]
        data[k] = v
    return data


def permit(commit):
    return {
        "revision": "M01-r47-replay",
        "commit": commit,
        "root": str(DEST),
        "plan": sha(HERE / "plan.json"),
        "source": sha(Path(__file__)),
        "budget_s": LIMIT,
    }


def authorize(h, commit):
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ,
        "no test dispatch",
    )
    require(
        h["scope"] == "M01 only"
        and h["start"] == INITIAL
        and h["published"] == PARENT
        and h["case"] == PLAN["case"]
        and h["motor"] == PLAN["motor"]
        and not h["pending"]
        and not h.get("pause")
        and not h["queued"]
        and h["inputs"] == sha(BASE / "m01/manifest.json")
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["model"] == PLAN["model"]
        and h["extension"] == EXTENSION
        and h["permit"] == permit(commit)
        and h["cost_s"] == PRIOR + 444.70
        and h["cost_s"] + LIMIT <= CEILING
        and sha(Path(h["brief"])) == h["mandate"],
        "authorization",
    )


def main():
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    commit = git("rev-parse", "HEAD")
    authorize(h, commit)
    require(
        git("rev-parse", "HEAD^") == PIN
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and not git("status", "--porcelain")
        and provenance()["versions"] == PLAN["versions"]
        and digest(generate()) == digest(PLAN),
        "drift",
    )
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{j}" for j in range(5, 47)]
        for p in prior:
            if (p / "run.lock").exists():
                fp = stack.enter_context((p / "run.lock").open())
                fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        start = time.monotonic()

        def check():
            monitor()
            require(
                read(hold) == h
                and not any((p / "pause").exists() for p in [DEST, *prior])
                and time.monotonic() - start < LIMIT,
                "guard",
            )

        check()
        DEST.mkdir(exist_ok=False)
        log = {"commit": commit, "stop": "interrupted", "attempts": []}
        f = DEST / "replay.json"
        persist(f, log)
        try:
            m = recover()
            lib = Shifted(bridge(DEST))
            for ns in PLAN["grids"]:
                check()
                item = {"step_ns": ns, "start_s": time.monotonic() - start}
                log["attempts"].append(item)
                persist(f, log)
                result, trace = pulse(
                    ns,
                    lib,
                    m,
                    PLAN,
                    check,
                    lambda diag: persist(DEST / "rejected.json", diag),
                )
                b = DEST / f"trace-{ns}.npz"
                with b.open("xb") as file:
                    np.savez(file, **dense(trace))
                target = DEST / f"result-{ns}.json"
                persist(target, {**result, "basis_sha": sha(b)})
                item.update(end_s=time.monotonic() - start, raw=sha(target))
                check()
            log["stop"] = "completed"
        except BaseException as e:
            log["stop"] = str(e)
            raise
        finally:
            log.update(
                elapsed_s=time.monotonic() - start,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            persist(f, log)


if __name__ == "__main__":
    main()
