"""Registered three-grid continuation across the historical startup failure."""

import contextlib
import fcntl
import os
import resource
import sys
import time
from pathlib import Path

from ..r30.run import (
    BASE,
    CFG,
    ROOT,
    bridge,
    git,
    persist,
    read,
    require,
    resources,
    sha,
)
from ..r36.rebuild import comparisons
from ..r36.run import check_evidence as previous_evidence
from ..r36.run import guards as previous
from ..r39.plan import chart
from ..r39.rebuild import checks
from .replay import START, STOP, pulse

HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r40"
PARENT = "f302cb1e933d6cdfcae6a1c5067dcfc8cce04e1d"


def guards():
    old = previous()
    source = [
        HERE / "__init__.py",
        HERE / "replay.py",
        HERE / "run.py",
        ROOT / "tests/app/test_m01_continuation_r40.py",
        HERE.parent / "r36/plan.json",
        HERE.parent / "r36/rebuild.py",
        HERE.parent / "r37/plan.json",
        HERE.parent / "r37/plan.py",
        HERE.parent / "r37/rebuild.py",
        HERE.parent / "r39/model.py",
        HERE.parent / "r39/plan.json",
        HERE.parent / "r39/plan.py",
        HERE.parent / "r39/rebuild.py",
    ]
    return {
        **old,
        "parent": PARENT,
        "start_ns": START,
        "end_ns": STOP,
        "source": {
            **old["source"],
            **{str(p.relative_to(ROOT)): sha(p) for p in source},
        },
        "inputs": {
            **old["inputs"],
            **{
                f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
                for k in range(36, 40)
            },
            **{
                f"m01-r36/{name}": sha(BASE / f"m01-r36/{name}")
                for name in [
                    "receipt.json",
                    *[f"result-{n}.json" for n in old["steps_ns"]],
                ]
            },
        },
    }


def check_evidence(plan):
    manifest = read(BASE / "m01-r36/manifest.json")
    paths = ["receipt.json", *[f"result-{ns}.json" for ns in plan["steps_ns"]]]
    require(
        all(
            plan["inputs"][f"m01-r36/{name}"] == manifest["artifacts"][name]
            for name in paths
        )
        and read(BASE / "m01-r36/receipt.json") == manifest["registration"],
        "prefix artifacts",
    )
    previous_evidence()
    comparisons()  # Recheck the completed grids, including the known 200 ns timing miss.
    limits = read(BASE / "m01-r3/freeze.json")["limits"]
    evidence = list(checks())
    require(
        len(evidence) == 75 and all(c["verdict"] == "pass" for c in evidence),
        "holdouts",
    )
    for key in ("gradient_wb_turn", "jacobian_error_h", "derivative_nm"):
        require(all(0 <= c[key] <= limits[key] for c in evidence), "derivatives")
    m = chart()
    require(min(m.bound()) > 1, "matrix bound")
    return m


def main():
    plan = read(HERE / "plan.json")
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ, "tests"
    )
    require(
        plan == guards()
        and git("rev-parse", "HEAD^") == PARENT
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and not git("status", "--porcelain"),
        "source",
    )
    require(
        h["published"] == PARENT
        and not h["pending"]
        and not h.get("pause")
        and h["scope"] == "M01 only"
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["cost_s"] + plan["budget_s"] <= 9000
        and h["case"] == CFG["winding"]["case_hash"]
        and h["motor"] == CFG["winding"]["motor_hash"]
        and sha(Path(h["brief"])) == h["mandate"]
        and h["permit"]
        == {
            "commit": git("rev-parse", "HEAD"),
            "revision": "M01-r40",
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
        },
        "authorization",
    )
    start = time.monotonic()
    status = OUT / "receipt.json"
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{j}" for j in range(5, 40)]
        for folder in prior:
            if (folder / "run.lock").exists():
                f = stack.enter_context((folder / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check():
            monitor()
            require(
                read(hold) == h
                and not any((p / "pause").exists() for p in prior)
                and time.monotonic() - start < plan["budget_s"],
                "guard",
            )

        check()
        require(not status.exists(), "already attempted")
        receipt = {
            **{k: h["permit"][k] for k in ("commit", "plan")},
            "stop": "interrupted",
            "attempts": [],
        }
        persist(status, receipt)
        try:
            model = check_evidence(plan)
            check()
            lib = bridge(OUT)
            for ns in plan["steps_ns"]:
                check()
                receipt["attempts"].append(ns)
                persist(status, receipt)
                result, trace = pulse(
                    ns,
                    lib,
                    model,
                    plan,
                    check,
                    lambda d: persist(OUT / "rejected.json", d),
                )
                persist(OUT / f"trace-{ns}.json", trace)
                persist(OUT / f"result-{ns}.json", result)
            check()
            receipt["stop"] = f"{STOP // 1000} us limit"
        except BaseException as e:
            receipt["stop"] = str(e)
            raise
        finally:
            receipt.update(
                seconds=time.monotonic() - start,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            persist(status, receipt)


if __name__ == "__main__":
    main()
