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

DEST = BASE / "m01-r44"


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


def transfer(pair, r):
    from ..r43.surface import inverse, state

    m, n = pair
    pitch = np.pi / 3
    k = int((r["theta"] - n.x[0]) // pitch)
    t = r["theta"] - k * pitch
    require(n.x[0] <= t <= m.x[-1] + pitch, "shared angle")
    a, b = m.u(t - pitch), n.u(t)
    i = np.array(r["amps"])
    d = b - a
    s = (i - a) @ d / (d @ d)
    row = {
        "us": r["end"] / 1000,
        "shift": k,
        "fraction": s,
        "transverse_A": np.linalg.norm(i - a - s * d),
        "nearest_A": min(np.linalg.norm(i - a), np.linalg.norm(i - b)),
    }
    for name, method in (("co", state), ("stored", inverse)):
        status = "outside"
        w = mwb = None
        if 0 <= s <= 1:
            try:
                est = method(pair, t, i)
            except ValueError as err:
                status = str(err)
            else:
                w = abs(est["nm"] - r["physical"]["nm"]) * 18961.8 * np.pi / 30
                mwb = 1000 * max(abs(est["psi"] - r["psi"]))
                status = "within" if w <= 250 and mwb <= 1 else "miss"
        row.update({name: status, name + "_W": w, name + "_mWb": mwb})
    return row


def main():
    from collections import Counter

    import matplotlib.pyplot as plt

    from ..r43.surface import models

    results = summarize()
    pair = models()
    data = [transfer(pair, r) for r, _ in rows()]
    write("transfer.csv", data)
    print(
        len(results), "fields, peak A", max(max(r[p] for p in "ABCD") for r in results)
    )
    print(
        "median, max distance A",
        np.percentile([r["transverse_A"] for r in data], [50, 100]),
    )
    fig, axs = plt.subplots(3, 1, sharex=True, figsize=(9, 7), layout="constrained")
    x = [r["us"] for r in data]
    for p, color in zip(
        "ABCD", ["#bc4714", "#197355", "#804695", "#9b7615"], strict=True
    ):
        axs[0].plot(x, [r[p] for r in results], label=p, color=color)
    axs[0].legend(ncol=4)
    axs[0].set_ylabel("Phase current (A)")
    axs[1].plot(x, [r["transverse_A"] for r in data], color="#553851")
    axs[1].set_ylabel("Distance from line (A)")
    for key, color in [("co", "#b34121"), ("stored", "#197355")]:
        print(key, Counter(r[key] for r in data))
        axs[2].scatter(
            x,
            [
                max(r[key + "_W"] / 250, r[key + "_mWb"])
                if r[key + "_W"] is not None
                else np.nan
                for r in data
            ],
            label=key,
            color=color,
            s=12,
        )
    axs[2].axhline(1, color="black", ls="--")
    axs[2].legend()
    axs[2].set(yscale="log", ylabel="Worst error / limit", xlabel="Startup time (µs)")
    axs[0].set_title(
        "Fixed command · Direct field placements · Gaps in error plot indicate unsupported states"
    )
    fig.savefig(DEST / "placement.png", dpi=145)
    plt.close(fig)


if __name__ == "__main__":
    main()
