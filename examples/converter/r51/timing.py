"""Check M01-r50 commutation timing from the public saved records."""

import csv
import hashlib
import json
import math
from itertools import pairwise
from pathlib import Path
from statistics import fmean

BASE = Path(__file__).resolve().parents[3] / "docs/validation/drive-lab/feasibility"
PHASES = "ABCD"
# The angle mask in r14/bridge.py has six rotor pitches per turn.
PITCH_DEG = 60
EDGE_KINDS = ("on", "off")
STAGES = ("request", "applied", "gate")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inputs(base):
    hashes = {}

    def load(name, digest=None):
        data = (base / name).read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        require(digest is None or actual == digest, f"hash mismatch for {name}")
        hashes[name] = actual
        return data.decode()

    r50 = json.loads(load("m01-r50/manifest.json"))
    r49_name, r48_name = "m01-r49/manifest.json", "m01-r48/manifest.json"
    r49 = json.loads(load(r49_name, r50["inputs"][r49_name]))
    r48 = json.loads(load(r48_name, r50["inputs"][r48_name]))
    config = json.loads(load("m01/manifest.json", r48["inputs"]["m01/manifest.json"]))
    prefix_name = "m01-r40/result-50.json"
    prefix = json.loads(load(prefix_name, r48["inputs"][prefix_name]))
    feedback = load("m01-r50/feedback.csv", r50["artifacts"]["feedback.csv"])
    windows = []
    for rev, name, manifest in [(49, "window-1.json", r49), (50, "window-2.json", r50)]:
        data = load(f"m01-r{rev}/{name}", manifest["artifacts"][name])
        windows.append(json.loads(data)["50"])
    return config, prefix, csv.DictReader(feedback.splitlines()), windows, hashes


def transitions(before, after, ns):
    return {
        (ns, p, "on" if new >= 0 else "off")
        for p, old, new in zip(PHASES, before, after, strict=True)
        if (old >= 0) != (new >= 0)
    }


def feedback_edges(feedback, prefix, period, slot, last_ns, mask_angle, angles):
    """Recover request and applied enable transitions, verifying the entire latch."""
    previous = prefix["samples"][-1]
    require(prefix["snapshots"][-1]["ns"] == previous["ns"] + period, "prefix clock")
    start_ns = previous["ns"] + period
    times = []
    requests = set()
    applied = set()
    for row in feedback:
        ns = int(row["ns"])
        request, duty = (
            [float(row[f"{key}_{p}"]) for p in PHASES] for key in ("request", "duty")
        )
        require(ns % period == slot, f"ADC phase at {ns}")
        require(duty == previous["request"], f"previous request latch at {ns}")
        require(all(x == -1 or 0 < x <= 1 for x in request + duty), f"duty at {ns}")
        for j, x in enumerate(request):
            enabled = angles[0] <= mask_angle(ns, j) < angles[1]
            require((x >= 0) == enabled, f"encoder mask at {ns} phase {PHASES[j]}")
        requests.update(transitions(previous["request"], request, ns))
        applied.update(transitions(previous["duty"], duty, ns))
        times.append(ns)
        previous = {"request": request, "duty": duty}
    require(times == list(range(start_ns, math.ceil(last_ns), period)), "ADC coverage")
    return requests, applied, times


def gate_edges(windows):
    """Read bridge enable edges from the saved masks and check window continuity."""
    events = set()
    chops = 0
    for w in windows:
        states = list(w["gates"]["first"])
        previous_key = (-1, -1)
        for ns, j, new in w["gates"]["effective"]:
            require(
                w["start_ns"] <= ns < w["end_ns"]
                and ns % w["step_ns"] == 0
                and 0 <= j < len(PHASES)
                and new in (0, 1, 3)
                and (ns, j) > previous_key,
                f"invalid gate edge at {ns}",
            )
            old = states[j]
            require(old != new, f"duplicate gate state at {ns}")
            # Code 1 keeps the lower switch on during upper-switch chopping.
            if (old == 0) != (new == 0):
                require({old, new} == {0, 3}, f"unexpected commutation mask at {ns}")
                events.add((ns, PHASES[j], "on" if new else "off"))
            else:
                chops += 1
            states[j] = new
            previous_key = (ns, j)
        require(states == w["gates"]["last"], "final gate mask")
    for a, b in pairwise(windows):
        require(a["gates"]["last"] == b["gates"]["first"], "boundary gate mask")
    return events, chops


def paired_rows(
    windows, mech_rate, angles, mask_angle, period, slot, switch_delay, obs
):
    """Pair edges by their independently calculated ADC, latch and gate times."""
    requests, applied, gates, times = obs
    start_ns, end_ns = windows[0]["start_ns"], windows[-1]["end_ns"]
    expected_requests, expected_applied, expected_gates = set(), set(), set()
    rows = []
    pitch_ns = PITCH_DEG / mech_rate
    for n in range(math.floor(times[0] / pitch_ns) - 2, math.ceil(end_ns / pitch_ns)):
        for j, phase in enumerate(PHASES):
            for edge, relative_deg in zip(EDGE_KINDS, angles, strict=True):
                ideal_deg = n * PITCH_DEG + j * PITCH_DEG / len(PHASES) + relative_deg
                ideal_ns = ideal_deg / mech_rate
                first_sample_ns = slot + period * math.ceil((ideal_ns - slot) / period)
                request_ns = first_sample_ns
                local_deg = mask_angle(request_ns, j)
                if (angles[0] <= local_deg < angles[1]) != (edge == "on"):
                    # The first sample can still have the old encoder count.
                    request_ns += period
                applied_ns = request_ns + period
                gate_ns = applied_ns + switch_delay[edge]
                request_key = request_ns, phase, edge
                applied_key = applied_ns, phase, edge
                gate_key = gate_ns, phase, edge
                if times[0] <= request_ns <= times[-1]:
                    expected_requests.add(request_key)
                if times[0] <= applied_ns <= times[-1]:
                    expected_applied.add(applied_key)
                if start_ns <= gate_ns < end_ns:
                    expected_gates.add(gate_key)
                if start_ns <= ideal_ns < end_ns:
                    row = {
                        "window": 1 if ideal_ns < windows[0]["end_ns"] else 2,
                        "phase": phase,
                        "edge": edge,
                        "phase_pitch": n,
                        "ideal_ns": ideal_ns,
                        "ideal_mech_deg": ideal_deg,
                        "first_sample_ns": first_sample_ns,
                    }
                    keys = request_key, applied_key, gate_key
                    for stage, key, observed in zip(
                        STAGES, keys, (requests, applied, gates), strict=True
                    ):
                        ns = key[0] if key in observed else None
                        row[f"expected_{stage}_ns"] = key[0]
                        row[f"{stage}_ns"] = ns
                        row[f"{stage}_lag_mech_deg"] = (
                            (ns - ideal_ns) * mech_rate if ns is not None else None
                        )
                    rows.append(row)
    for name, expected, observed in (
        ("request", expected_requests, requests),
        ("applied", expected_applied, applied),
        ("gate", expected_gates, gates),
    ):
        require(
            expected == observed,
            f"{name} edge mismatch, missing {len(expected - observed)}, "
            f"unexpected {len(observed - expected)}",
        )
    return sorted(rows, key=lambda r: r["ideal_ns"])


def lag_summary(rows):
    summary = {"ideal_events": len(rows)}
    for name in STAGES:
        lag = [r[f"{name}_lag_mech_deg"] for r in rows if r[f"{name}_ns"] is not None]
        summary[name] = {
            "count": len(lag),
            "outside_saved_coverage": len(rows) - len(lag),
            "min_mech_deg": min(lag, default=None),
            "mean_mech_deg": fmean(lag) if lag else None,
            "max_mech_deg": max(lag, default=None),
        }
    return summary


def audit(dest, base=BASE):
    """Write one row per ideal crossing and grouped delay statistics."""
    cfg, prefix, feedback, windows, hashes = inputs(base)
    config, ctrl = cfg["config"], cfg["control"]
    mech_rate = config["rpm"] * 6e-9
    period = round(1e9 / config["control_hz"])
    angles = ctrl["on_deg"], ctrl["off_deg"]
    require(
        config["adc_hz"] == config["pwm_hz"] == config["control_hz"]
        and config["delay_us"] * 1000 == period
        and cfg["bridge"]["slot"] == "half period"
        and cfg["bridge"]["offset_cycles"] == 0
        and config["sample_jitter_ns"] == 0,
        "unsupported controller timing",
    )
    slot = period // 2
    switch_delay = {
        "on": config["blank_ns"] + config["turn_on_ns"],
        "off": config["turn_off_ns"],
    }
    pitch_ns = PITCH_DEG / mech_rate
    for i, w in enumerate(windows):
        require(
            w["step_ns"] == 50
            and math.isclose(w["start_ns"], (4 + 32 * i) * pitch_ns, rel_tol=1e-14)
            and math.isclose(w["end_ns"], (36 + 32 * i) * pitch_ns, rel_tol=1e-14),
            "unexpected window pitch bounds",
        )

    def mask_angle(ns, j):
        counts = config["encoder_counts"]
        encoder = math.floor(ns * mech_rate * counts / 360)
        return PITCH_DEG * ((6 * encoder / counts - j / len(PHASES)) % 1)

    end_ns = windows[-1]["end_ns"]
    requests, applied, times = feedback_edges(
        feedback, prefix, period, slot, end_ns, mask_angle, angles
    )
    gates, chops = gate_edges(windows)
    rows = paired_rows(
        windows,
        mech_rate,
        angles,
        mask_angle,
        period,
        slot,
        switch_delay,
        (requests, applied, gates, times),
    )
    require(len(rows) == 64 * len(PHASES) * len(EDGE_KINDS), "ideal edge coverage")
    summary = {
        "source_sha256": hashes,
        "rpm": config["rpm"],
        "rotor_pitch_mech_deg": PITCH_DEG,
        "phase_local_angles_mech_deg": dict(zip(EDGE_KINDS, angles, strict=True)),
        "encoder_counts_per_turn": config["encoder_counts"],
        "adc_slot_ns": slot,
        "carrier_period_ns": period,
        "gate_delay_from_applied_ns": switch_delay,
        "feedback_samples": len(times),
        "previous_request_latch_values_checked": len(times) * len(PHASES),
        "crossings_delayed_an_extra_sample_by_encoder": sum(
            r["expected_request_ns"] > r["first_sample_ns"] for r in rows
        ),
        "gate_grid_ns": 50,
        "excluded_pwm_chop_edges": chops,
        "all": lag_summary(rows),
        "by_edge": {
            edge: lag_summary([r for r in rows if r["edge"] == edge])
            for edge in EDGE_KINDS
        },
        "by_phase": {
            phase: {
                edge: lag_summary(
                    [r for r in rows if r["phase"] == phase and r["edge"] == edge]
                )
                for edge in EDGE_KINDS
            }
            for phase in PHASES
        },
    }
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / "timing.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (dest / "timing.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary
