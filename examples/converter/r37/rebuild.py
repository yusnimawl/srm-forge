"""Audit the ADC chain and the field placements without replaying the solver."""

import csv

import numpy as np

from ..r28.run import verify
from ..r31.plan import request
from .plan import (
    BASE,
    CARRIER,
    CFG,
    HERE,
    PLAN,
    PREVIOUS,
    START,
    STOP,
    command,
    cut,
    digest,
    read,
    require,
    sha,
)

DEST = BASE / "m01-r37"


def rows():
    require(
        sha(HERE / "plan.json") == read(DEST / "receipt.json")["plan"], "registration"
    )
    for f, h in PLAN["inputs"].items():
        require(sha(BASE / f) == h, "input")
    before = read(PREVIOUS)
    prev = before["snapshots"][-1]
    state = {"amps": prev["amps"], "psi": prev["flux"], "end": START}
    duty = np.array(before["samples"][-1]["request"])
    z = np.array(before["samples"][-1]["integrator"])
    ledger = read(DEST / "ledger.json")
    n = 0
    for start, s in zip(
        range(START, STOP, CARRIER), read(DEST / "gates.json"), strict=True
    ):
        require(
            s["amps"] == state["amps"] and start == s["ns"] == state["end"],
            "controller clock",
        )
        u, z, adc = command(start * 1e-9, np.array(state["amps"]), z, CFG)
        require(
            np.array_equal(s["adc"], adc)
            and np.array_equal(u, s["request"])
            and np.array_equal(z, s["integrator"]),
            "controller",
        )
        for q in cut(s["gates"], start, PLAN["max_step_ns"]):
            g = np.array(q["gates"])
            require(
                np.array_equal(q["duty"], duty)
                and np.array_equal(
                    q["v"], np.where(g == 3, 293, np.where(g == 0, -297, -2))
                ),
                "gate",
            )
            expected = request(state, q)
            item = ledger[n]
            f = DEST / f"n{q['end']}.json"
            require(
                item["end"] == q["end"]
                and item["id"] == digest(expected)
                and sha(f) == item["raw"],
                "ledger",
            )
            r = read(f)
            require(digest({k: r[k] for k in expected}) == digest(expected), "step")
            verify(r)
            yield r, item["end_s"] - item["start_s"]
            state = r
            n += 1
        duty = u
    require(n == len(ledger) and state["end"] == STOP, "coverage")


def write(name, rows):
    with (DEST / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def summarize():
    results = []
    for r, seconds in rows():
        p = r["physical"]
        results.append(
            {
                "time_us": r["end"] / 1000,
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
    write("placement.csv", results)
    controls = []
    for sample in read(DEST / "gates.json"):
        controls.append(
            {
                "time_us": sample["ns"] / 1000,
                **{
                    key + "_" + p: s[j]
                    for key, s in [
                        ("amps", sample["amps"]),
                        ("adc", sample["adc"]),
                        ("integrator", sample["integrator"]),
                        ("applied", sample["gates"][0]["duty"]),
                        ("next", sample["request"]),
                    ]
                    for j, p in enumerate("ABCD")
                },
            }
        )
    write("commands.csv", controls)
    return results


def transfer():
    """Test domain membership only, never evaluate out-of-domain torque."""
    from ..r35.local import build
    from .plan import CRITICAL

    m, _ = build()
    values = []
    for r, _ in rows():
        t = r["theta"] - np.pi / 3
        if m.x[0] <= t <= m.x[-1]:
            d = np.linalg.norm(m.u(t) - r["amps"])
            values.append(
                {"time_ns": r["end"], "distance_a": d, "within_radius": bool(d <= 1.27)}
            )
        if r["end"] == CRITICAL:
            print(
                "historical failure time",
                r["amps"],
                r["physical"]["nm"],
                np.linalg.eigvalsh(r["physical"]["h"])[0] * 1e6,
            )
    write("transfer.csv", values)
    print(
        "inside previous pitch radius",
        sum(x["within_radius"] for x in values),
        len(values),
        "median A",
        np.median([x["distance_a"] for x in values]),
    )


if __name__ == "__main__":
    transfer()
    import matplotlib.pyplot as plt

    results = summarize()
    t = [r["time_us"] for r in results]
    fig, (ax, torque) = plt.subplots(
        2, 1, figsize=(9, 5.6), layout="constrained", sharex=True
    )
    for p, color in zip(
        "ABCD", ["#b34d12", "#756480", "#19825a", "#993b64"], strict=True
    ):
        y = [r[p] for r in results]
        ax.plot(t, y, "o-", ms=3, lw=1.4, color=color, label=p)
        print(p, max(y), t[np.argmax(y)])
    ax.legend(ncol=4)
    ax.set(
        title="Direct field samples · one startup history", ylabel="Phase current (A)"
    )
    torque.plot(
        t, [r["arkkio_nm"] for r in results], "o-", ms=3, lw=1.5, color="#3d5c36"
    )
    torque.set(ylabel="Field torque (N·m)", xlabel="Time since spinning startup (µs)")
    for a in (ax, torque):
        a.grid(alpha=0.2)
        for s in range(START, STOP + CARRIER, CARRIER):
            a.axvline(s / 1000, lw=0.65, ls="--", alpha=0.4, color="#777777")
    fig.savefig(DEST / "placement.png", dpi=150)
