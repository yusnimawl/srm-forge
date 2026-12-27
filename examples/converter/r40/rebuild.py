"""Audit the public M01-r40 records and plot the fixed-speed startup window."""

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2] / "docs/validation/drive-lab/feasibility"
DEST = BASE / "m01-r40"
RUN_COMMIT = "9cad2d271731c25a97693f464e381da1f66d3e3a"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, what):
    if not ok:
        raise ValueError(what)


def adc_codes(samples, times, quantum):
    require([s["ns"] for s in samples] == times, "ADC sample times")
    amps = np.array([s["amps"] for s in samples])
    codes = np.floor(amps / quantum + 0.5).astype(int)
    require(
        np.allclose([s["adc"] for s in samples], codes * quantum, rtol=0, atol=1e-12),
        "ADC quantization",
    )
    return codes


def verify_events(r, prefix, start, stop, carrier, on_delay, off_delay):
    """Derive continuous edges from applied duty and check recorded grid edges."""
    initial = prefix["snapshots"][-1]["gates"]
    step = r["ns"]
    events = sorted(r["effective"])
    require(
        all(start <= t < stop and (t - start) % step == 0 for t, _, _ in events),
        "effective event grid",
    )
    gates = initial.copy()
    expected = []
    skipped = []
    remaining = iter(events)
    edge = next(remaining, None)
    for sample in r["samples"]:
        t = sample["ns"]
        for j, duty in enumerate(sample["duty"]):
            require(duty < 0 or 0.75 < duty <= 1, "duty domain")
            on = duty > 0
            require(gates[j] in (0, 3), "carrier boundary gates")
            if on != (gates[j] == 3):
                expected.append(
                    [t + (on_delay if on else off_delay), j, 3 if on else 0]
                )
            if 0 < duty < 1:
                width = (1 - duty) * carrier
                if width <= off_delay:
                    skipped.append([t, j, width])
                else:
                    crest = duty * carrier / 2
                    expected.extend(
                        [
                            [t + crest + off_delay, j, 1],
                            [t + carrier - crest + on_delay, j, 3],
                        ]
                    )
        while edge is not None and edge[0] < t + carrier:
            _, phase, state = edge
            require(gates[phase] != state, "duplicate gate state")
            gates[phase] = state
            edge = next(remaining, None)
    expected.sort()
    require(
        expected == sorted(r["expected"]) and skipped == r["skipped"],
        "carrier prediction",
    )
    delays = []
    for actual, predicted in zip(events, expected, strict=True):
        delay = actual[0] - predicted[0]
        require(
            actual[1:] == predicted[1:] and -1e-5 <= delay <= step + 1e-5, "edge delay"
        )
        delays.append(delay)
    require(np.allclose(delays, r["errors_ns"], rtol=0, atol=1e-9), "recorded delays")
    gates = initial.copy()
    remaining = iter(events)
    edge = next(remaining, None)
    for snapshot in r["snapshots"]:
        while edge is not None and edge[0] < snapshot["ns"]:
            _, phase, state = edge
            gates[phase] = state
            edge = next(remaining, None)
        require(snapshot["gates"] == gates, "snapshot gates")
    return max(delays), len(skipped)


def verify_energy(r, dt, resistance, energy_limit):
    copper = resistance * dt * np.dot(r["rms_a"], r["rms_a"])
    terminal = r["incoming_j"] - r["returned_j"] - r["device_j"]
    balance = (terminal - copper - r["change_j"] - r["converted_j"]) / dt
    require(
        min(r["incoming_j"], r["returned_j"], r["device_j"], copper) >= 0
        and abs(terminal - r["terminal_j"]) < 1e-9
        and abs(copper - r["copper_j"]) < 1e-10
        and abs(balance - r["balance_w"]) < 1e-6
        and abs(balance) <= energy_limit,
        "signed energy balance",
    )
    return r["converted_j"] / dt, balance


def comparisons():
    plan = read(HERE / "plan.json")
    receipt = read(DEST / "receipt.json")
    start, stop = plan["start_ns"], plan["end_ns"]
    steps = plan["steps_ns"]
    require(
        receipt["plan"] == sha(HERE / "plan.json")
        and receipt["commit"] == RUN_COMMIT
        and receipt["attempts"] == steps
        and receipt["stop"] == f"{stop // 1000} us limit"
        and 0 < receipt["seconds"] <= plan["budget_s"]
        and receipt["peak_kib"] > 0,
        "run receipt",
    )
    cfg_file = BASE / "m01/manifest.json"
    require(sha(cfg_file) == plan["inputs"]["m01/manifest.json"], "configuration")
    cfg = read(cfg_file)
    config = cfg["config"]
    carrier = 10**9 // config["pwm_hz"]
    quantum = cfg["bridge"]["adc_max_a"] / (2 ** config["adc_bits"] - 1)
    times = list(range(start, stop, carrier))
    results = {n: read(DEST / f"result-{n}.json") for n in steps}
    ref = results[50]
    ref_codes = adc_codes(ref["samples"], times, quantum)
    prior_file = BASE / "m01-r37/gates.json"
    prior_manifest = prior_file.with_name("manifest.json")
    require(
        sha(prior_manifest) == plan["inputs"]["m01-r37/manifest.json"]
        and sha(prior_file) == read(prior_manifest)["artifacts"][prior_file.name],
        "R37 comparison provenance",
    )
    prior_codes = adc_codes(read(prior_file), times, quantum)
    rows = []
    for n, r in results.items():
        prefix_file = BASE / f"m01-r36/result-{n}.json"
        require(
            sha(prefix_file) == plan["inputs"][f"m01-r36/result-{n}.json"], "prefix"
        )
        prefix = read(prefix_file)
        samples = r["samples"]
        snapshots = r["snapshots"]
        stamps = [s["ns"] for s in snapshots]
        require(
            r["ns"] == n
            and stamps == sorted(set(stamps))
            and start < stamps[0] <= stamps[-1] == stop
            and all((t - start) % n == 0 for t in stamps)
            and prefix["snapshots"][-1]["ns"] == start
            and prefix["snapshots"][-1]["amps"] == samples[0]["amps"]
            and [s["duty"] for s in samples]
            == [
                prefix["samples"][-1]["request"],
                *[s["request"] for s in samples[:-1]],
            ],
            "window and delayed command",
        )
        far = max(snapshots, key=lambda s: s["distance_a"])
        require(
            far["ns"] == r["furthest_ns"]
            and far["distance_a"] == r["max_distance_a"] <= plan["radius_a"]
            and max(r["peak_a"]) <= plan["guard_a"],
            "support guard",
        )
        codes = adc_codes(samples, times, quantum)
        delay, skipped = verify_events(
            r,
            prefix,
            start,
            stop,
            carrier,
            config["blank_ns"] + config["turn_on_ns"],
            config["turn_off_ns"],
        )
        converted, balance = verify_energy(
            r,
            (stop - start) * 1e-9,
            cfg["winding"]["resistance"],
            config["checks"]["energy_w"],
        )
        rows.append(
            {
                "step_ns": n,
                "worst_delay_ns": delay,
                "timing_pass": delay <= config["checks"]["timing_ns"],
                "converted_w": converted,
                "balance_w": balance,
                "peak_drift_a": np.max(abs(np.subtract(r["peak_a"], ref["peak_a"]))),
                "rms_drift_a": np.max(abs(np.subtract(r["rms_a"], ref["rms_a"]))),
                "max_distance_a": far["distance_a"],
                "furthest_ns": far["ns"],
                "adc_changes_vs_50ns": np.count_nonzero(codes != ref_codes),
                "adc_changes_vs_r37": np.count_nonzero(codes != prior_codes),
                "max_adc_delta_vs_50ns_codes": np.max(abs(codes - ref_codes)),
                "max_adc_delta_vs_r37_codes": np.max(abs(codes - prior_codes)),
                "suppressed_notches": skipped,
            }
        )
    return rows, ref, cfg


def plot(ref, cfg):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    initial = read(BASE / "m01-r36/result-50.json")["snapshots"][-1]
    snapshots = [initial, *ref["snapshots"]]
    x = np.array([s["ns"] for s in snapshots]) / 1000
    amps = np.array([s["amps"] for s in snapshots])
    torque = [s["nm"] for s in snapshots]
    fig, (current_ax, torque_ax) = plt.subplots(
        2, 1, sharex=True, figsize=(9, 5.8), height_ratios=(1.25, 1)
    )
    fig.subplots_adjust(left=0.12, right=0.965, bottom=0.15, top=0.80, hspace=0.18)
    fig.patch.set_facecolor("#faf9f6")
    fig.text(
        0.12,
        0.935,
        "M01-r40 startup replay",
        fontsize=20,
        fontweight="bold",
        color="#202322",
    )
    rpm = cfg["config"]["rpm"]
    fig.text(
        0.12,
        0.88,
        f"20 kHz PWM  ·  50 ns integration step  ·  {rpm:,.1f} r/min prescribed",
        fontsize=10,
        color="#4c524e",
    )
    for j, (phase, color) in enumerate(
        zip("ABCD", ("#247360", "#a74026", "#773d79", "#9a6700"), strict=True)
    ):
        current_ax.plot(x, amps[:, j], color=color, lw=1.7, label=f"Phase {phase}")
    current_ax.legend(
        ncols=4, loc="lower left", bbox_to_anchor=(0, 1.01), frameon=False
    )
    torque_ax.plot(x, torque, color="#2f3432", lw=1.4, marker=".", ms=3)
    torque_ax.axhline(0, color="#797d76", lw=0.8, ls="--")
    for ax in (current_ax, torque_ax):
        ax.set_facecolor("#faf9f6")
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#dfded8", linewidth=0.7)
        ax.set_axisbelow(True)
    current_ax.set(ylabel="Phase current (A)", ylim=(0, 60))
    torque_ax.set(
        ylabel="Electromagnetic torque (N·m)",
        xlabel="Replay time (µs)",
        xlim=(x[0], x[-1]),
    )
    torque_ax.set_xticks(x[0] + np.arange(0, x[-1] - x[0] + 1, 50))
    fig.text(
        0.12,
        0.035,
        "Lines connect saved snapshots from the fixed-speed transient.",
        fontsize=9,
        color="#4c524e",
    )
    fig.savefig(DEST / "startup.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    data, reference, config = comparisons()
    with (DEST / "grid.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    plot(reference, config)


def startup():
    from ..r33.replay import currents
    from ..r37.plan import STEP
    from ..r39.model import chart

    r = read(DEST / "critical.json")["state"]
    require(r["ns"] == 1144100, "critical")
    H = np.array(r["matrix"])
    R = read(BASE / "m01/manifest.json")["winding"]["resistance"]
    i, res, _ = currents(H + np.eye(4) * R * 25e-9, np.array(r["target"]))
    np.testing.assert_allclose(res, r["residual"], atol=1e-13)
    np.testing.assert_allclose(i, r["amps"], atol=1e-10)
    s = chart().state(r["theta"] / STEP, i)
    for k, key in [("h", "matrix"), ("nm", "nm"), ("psi", "flux")]:
        np.testing.assert_allclose(s[k], r[key], atol=1e-11)
    print("critical", np.linalg.eigvalsh(H).min() * 1e6, s["nm"])
    for n in (200, 100, 50):
        times = np.array([225, 50, 550, 550])
        sections = []
        for k in (23, 30, 36, 40):
            p = BASE / f"m01-r{k}/result-{n}.json"
            if k != 40:
                require(
                    sha(p) == read(p.parent / "manifest.json")["artifacts"][p.name],
                    "prefix",
                )
            sections.append(read(p))
        rms = np.sqrt(
            np.average(
                np.array([s["rms_a"] for s in sections]) ** 2, axis=0, weights=times
            )
        )
        peak = np.max([s["peak_a"] for s in sections], axis=0)
        yield {
            "step_ns": n,
            "converted_w": sum(s["converted_j"] for s in sections)
            / (times.sum() * 1e-6),
            **dict(zip(["peak_" + p for p in "ABCD"], peak, strict=True)),
            **dict(zip(["rms_" + p for p in "ABCD"], rms, strict=True)),
        }


if __name__ == "__main__":
    totals = list(startup())
    with (DEST / "startup.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=totals[0], lineterminator="\n")
        w.writeheader()
        w.writerows(totals)
