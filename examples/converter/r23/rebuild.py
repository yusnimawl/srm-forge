"""Compact three-grid startup and gate comparison."""

import csv

import numpy as np

from .run import BASE, HERE, Startup, guards, read, require, sha

DEST = BASE / "m01-r23"


def rows():
    m = Startup()
    receipt = read(DEST / "receipt.json")
    require(
        sha(HERE / "plan.json") == receipt["plan"]
        and guards() == read(HERE / "plan.json"),
        "registration",
    )
    for n in receipt["attempts"]:
        d = read(DEST / f"result-{n}.json")
        for r in d["snapshots"]:
            p = m.state(r["tick"], np.array(r["amps"]))
            np.testing.assert_allclose(p["psi"], r["flux"], atol=1e-12)
            np.testing.assert_allclose(p["nm"], r["nm"], atol=1e-10)
        err = (
            d["incoming_j"]
            - sum(
                d[k + "_j"] for k in ("return", "heat", "device", "stored", "converted")
            )
        ) / 225e-6
        require(abs(err - d["balance_w"]) < 1e-7, "balance")
        yield {
            "step_ns": n,
            "extinction_ns": d["extinction_ns"],
            "return_mj": d["return_j"] * 1000,
            "peak_d_a": d["peak_a"][3],
            "rms_d_a": d["rms_a"][3],
            "balance_w": err,
            "max_distance_a": d["max_distance_a"],
            "next_duty": d["samples"][-1]["request"][3],
        }


if __name__ == "__main__":
    import matplotlib.pyplot as plt

    data = list(rows())
    print(data)
    with (DEST / "startup.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
    s = read(DEST / "result-50.json")["snapshots"]
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(8, 5), layout="constrained")
    t = np.array([r["ns"] for r in s]) / 1e3
    for j, k in enumerate("BCD", 1):
        axes[0].plot(
            t,
            [r["amps"][j] for r in s],
            label=k,
            color=["#222222", "#aa3d39", "#a56a04", "#175848"][j],
        )
    axes[0].set_ylabel("Phase current (A)")
    axes[0].legend()
    axes[1].plot(t, [r["nm"] for r in s], color="#175848")
    axes[1].set(xlabel="Time from startup (µs)", ylabel="Torque (N·m)")
    for ax in axes:
        ax.grid(alpha=0.2)
        for x in (125.2, data[-1]["extinction_ns"] / 1e3):
            ax.axvline(x, ls="--", color="#888888")
    fig.savefig(DEST / "startup.png", dpi=155)
