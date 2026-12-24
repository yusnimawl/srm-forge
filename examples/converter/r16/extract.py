"""Read only the self linkage columns of the pinned local r1 map."""

import hashlib
import os
import resource
import time
from pathlib import Path

import numpy as np

from ..r15.run import ROOT, git, persist, resources
from .model import Table
from .rebuild import BASE, HERE, read, records, require, sha

OUT = ROOT / "runs/m01-r16"


def main():
    start = time.monotonic()
    plan = read(HERE / "plan.json")
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    require(
        h["verified"] == h["published"] == plan["parent"] == git("rev-parse", "HEAD^")
        and h["scope"] == "M01 only"
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["cost_s"] + plan["budget_s"] <= 9000
        and not h["pending"]
        and not h.get("pause")
        and sha(Path(h["brief"])) == h["mandate"]
        and not git("status", "--porcelain")
        and h["analysis"] == sha(HERE / "plan.json"),
        "guard",
    )
    with resources(OUT) as check:
        f = OUT / "receipt.json"
        require(not f.exists(), "already attempted")
        status = {
            "commit": git("rev-parse", "HEAD"),
            "plan": sha(HERE / "plan.json"),
            "stop": "interrupted",
        }
        persist(f, status)
        try:
            for name, v in plan["inputs"].items():
                require(sha(BASE / name) == v, "inputs")
            table = np.load(ROOT / "runs/m01-r1/table.npy")
            m = read(BASE / "m01/manifest.json")["map"]
            require(
                hashlib.sha256(table.tobytes()).hexdigest() == m["table_sha256"],
                "table",
            )
            model = Table(table[:, :121], m["current_step_a"])
            rows = []
            for group, label, r in records():
                check()
                require(
                    read(hold) == h
                    and time.monotonic() - start < plan["budget_s"]
                    and not any(
                        (OUT.parent / f"m01-r{k}/pause").exists() for k in range(5, 16)
                    ),
                    "stop",
                )
                rows.append(
                    {
                        "id": [group, label],
                        "data": model.coefficients(r["tick"], np.array(r["amps"])),
                    }
                )
            persist(OUT / "coefficients.json", rows)
            status["stop"] = "completed"
        finally:
            status.update(
                seconds=time.monotonic() - start,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            persist(f, status)


if __name__ == "__main__":
    main()
