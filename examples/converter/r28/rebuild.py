"""Verify the gate history, circuit targets, fields and placement cost."""

import csv

import numpy as np

from .plan import BASE, HERE, PLAN, PREVIOUS, cut, digest, read, require, sha, target
from .run import verify

DEST = BASE / "m01-r28"


def rows():
    require(sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "plan")
    for f, h in PLAN["inputs"].items():
        require(sha(BASE / f) == h, "seed")
    init = read(PREVIOUS)["snapshots"][-1]
    prev = {"psi": init["flux"], "amps": init["amps"]}
    for q, record in zip(
        cut(read(DEST / "gates.json"), PLAN["max_step_ns"]),
        read(DEST / "ledger.json"),
        strict=True,
    ):
        t, extra = target(prev, q)
        expected = {**q, "target": t, "extra": extra}
        f = DEST / f"n{q['end']}.json"
        require(record["id"] == digest(expected) and sha(f) == record["raw"], "ledger")
        r = read(f)
        require(digest({k: r[k] for k in expected}) == digest(expected), "step")
        verify(r)
        yield r, record["end_s"] - record["start_s"]
        prev = r


if __name__ == "__main__":
    result = []
    for r, seconds in rows():
        p = r["physical"]
        result.append(
            {
                "end_ns": r["end"],
                "step_ns": r["end"] - r["start"],
                "gates": "".join(map(str, r["gates"])),
                **dict(zip("ABCD", r["amps"], strict=True)),
                "arkkio_nm": p["nm"],
                "virtual_nm": p["vw"],
                "min_uh": 1e6 * np.linalg.eigvalsh(p["h"]).min(),
                "residual": r["field_residual"],
                "iterations": r["iterations"],
                "solve_s": seconds,
            }
        )
    with (DEST / "placement.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=result[0], lineterminator="\n")
        w.writeheader()
        w.writerows(result)
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4.1), layout="constrained")
    first = read(PREVIOUS)["snapshots"][-1]
    times = [first["ns"] / 1000] + [r["end_ns"] / 1000 for r in result]
    for j, phase in enumerate("ABCD"):
        ax.plot(
            times,
            [first["amps"][j]] + [r[phase] for r in result],
            "o-",
            lw=1.6,
            ms=4,
            color=["#b34d12", "#756480", "#19825a", "#993b64"][j],
            label=phase,
        )
    for row in read(DEST / "gates.json"):
        if row["gates"][3] == 1:
            ax.axvspan(
                row["start"] / 1000,
                row["end"] / 1000,
                color="#edbb4b",
                alpha=0.25,
                label="D freewheel",
            )
    ax.legend(ncol=5, loc="upper center")
    ax.set(
        xlabel="Time since spinning startup (µs)",
        ylabel="Phase current (A)",
        ylim=(-3, 62),
        title="First partial duty · field samples only",
    )
    ax.grid(alpha=0.16)
    fig.savefig(DEST / "placement.png", dpi=150)
