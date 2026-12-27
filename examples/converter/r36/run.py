"""Registered direct comparison of PWM edges and ADC codes beyond one rotor pitch."""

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
from ..r33.replay import START, STOP, pulse
from ..r33.run import check_evidence as previous_evidence
from ..r33.run import guards as previous
from ..r35.rebuild import build, checks

HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r36"
PARENT = "b9870182cdeb586edf39562262020411ec901d06"


def guards():
    old = previous()
    source = [
        HERE / "run.py",
        HERE.parent / "r35/local.py",
        HERE.parent / "r35/rebuild.py",
        HERE.parent / "r32/probes.py",
        HERE.parent / "r32/envelope.py",
    ]
    return {
        **{k: old[k] for k in ["budget_s", "offset", "steps_ns"]},
        "parent": PARENT,
        "start_ns": START,
        "end_ns": STOP,
        "guard_a": 170,
        "radius_a": 1.27,
        "source": {
            **old["source"],
            **{str(p.relative_to(ROOT)): sha(p) for p in source},
        },
        "inputs": {
            **old["inputs"],
            **{
                f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
                for k in range(33, 36)
            },
            **{
                f"m01-r30/result-{n}.json": sha(BASE / f"m01-r30/result-{n}.json")
                for n in old["steps_ns"]
            },
        },
    }


def check_evidence():
    limits = read(BASE / "m01-r3/freeze.json")["limits"]
    evidence = list(checks())
    require(
        len(evidence) == 8 and all(c["verdict"] == "pass" for c in evidence),
        "holdouts",
    )
    for key in ("gradient_wb_turn", "jacobian_error_h", "derivative_nm"):
        require(max(c[key] for c in evidence) <= limits[key], "derivatives")
    original = previous_evidence()
    m, j = build()
    for old, new in zip(
        [original.H, original.u, original.p, original.w],
        [m.H, m.u, m.p, m.w],
        strict=True,
    ):
        require(
            (old.c[:, :j] == new.c[:, :j]).all()
            and (old.c[:, j + 1 :] == new.c[:, j + 4 :]).all(),
            "outside patch",
        )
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
        and h["cost_s"] + 60 <= 9000
        and h["case"] == CFG["winding"]["case_hash"]
        and h["motor"] == CFG["winding"]["motor_hash"]
        and sha(Path(h["brief"])) == h["mandate"]
        and h["permit"]
        == {
            "commit": git("rev-parse", "HEAD"),
            "revision": "M01-r36",
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
        },
        "authorization",
    )
    start = time.monotonic()
    status = OUT / "receipt.json"
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{j}" for j in range(5, 36)]
        for folder in prior:
            if (folder / "run.lock").exists():
                f = stack.enter_context((folder / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check():
            monitor()
            require(
                read(hold) == h
                and not any((p / "pause").exists() for p in prior)
                and time.monotonic() - start < 60,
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
            model = check_evidence()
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
            receipt["stop"] = "825 us limit"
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
