"""Offline integration of a fixed-speed M01 replay on exact window boundaries."""

from itertools import chain
from math import isfinite, pi

import numpy as np

from ..r47.replay import CFG

CONFIG = CFG["config"]
RESISTANCE = CFG["winding"]["resistance"]
OMEGA = CONFIG["rpm"] * pi / 30
BUS = CONFIG["bus_v"]
SWITCH = CONFIG["switch_v"]
DIODE = CONFIG["diode_v"]
DROPS = {"U": SWITCH, "L": SWITCH, "D1": DIODE, "D2": DIODE}
STEPS = CONFIG["checks"]["steps_ns"]
STATE = {"amps": (4,), "flux": (4,), "nm": (), "stored_j": ()}


def _array(trace, key, shape):
    data = np.asarray(trace[key], dtype=float)
    if data.shape != shape or not np.isfinite(data).all():
        raise ValueError(f"invalid {key} array, expected shape {shape}")
    return data


def _measurements(ends, start, end, step, prior, state, gates, voltage):
    # Select rows with positive overlap. Gates and voltages apply from the
    # beginning of each row, and the four state variables are linear per row.
    rows = slice(
        np.searchsorted(ends, start, side="right"),
        np.searchsorted(ends, end, side="left") + 1,
    )
    ends = ends[rows]
    begins = ends - step
    left = np.maximum(begins, start)
    right = np.minimum(ends, end)
    interval = (right - left) * 1e-9
    a = {}
    b = {}
    for key, shape in STATE.items():
        initial = prior[key][rows]
        slope = (state[key][rows] - initial) / step
        left_offset = left - begins
        right_offset = right - begins
        if shape:
            left_offset = left_offset[:, None]
            right_offset = right_offset[:, None]
        a[key] = initial + slope * left_offset
        b[key] = initial + slope * right_offset
        # Keep exact saved values at full endpoints, including current zeros.
        b[key][right == ends] = state[key][rows][right == ends]

    old, new = a["amps"], b["amps"]
    mean = (old + new) / 2
    charge = interval[:, None] * mean
    square = interval[:, None] * (old**2 + old * new + new**2) / 3
    active = mean > 0
    peak = np.maximum(old, new)
    g = gates[rows]
    masks = {"U": g == 3, "L": g != 0, "D1": g != 3, "D2": g == 0}
    devices = {
        device: {
            "conduction_s": (interval[:, None] * mask * active).sum(axis=0),
            "charge_c": (charge * mask).sum(axis=0),
            "square_a2s": (square * mask).sum(axis=0),
            "peak_a": (peak * mask).max(axis=0),
        }
        for device, mask in masks.items()
    }
    energies = {
        "incoming": BUS * charge[g == 3].sum(),
        "returned": BUS * charge[g == 0].sum(),
        "terminal": (charge * voltage[rows]).sum(),
        "copper": RESISTANCE * square.sum(),
        "converted_torque": OMEGA * np.sum(interval * (a["nm"] + b["nm"]) / 2),
        "flux_work": np.sum(mean * (b["flux"] - a["flux"])),
        "stored_change": b["stored_j"][-1] - a["stored_j"][0],
    }
    times = np.column_stack((left, right)).ravel()
    currents = np.stack((old, new), axis=1).reshape(-1, 4)
    torque = np.column_stack((a["nm"], b["nm"])).ravel()
    return energies, devices, square.sum(axis=0), times, currents, torque


def _extrema(values, times, minimize):
    indices = (np.argmin if minimize else np.argmax)(values, axis=0)
    return np.take_along_axis(values, np.expand_dims(indices, 0), axis=0)[0], times[
        indices
    ]


def measure(traces, start_ns, end_ns):
    """Integrate a half-open window over chronological, contiguous replay chunks.

    Each np.load-like chunk contains right endpoints `ns`, current `amps` in
    A, `flux` in Wb-turn, electromagnetic `nm` in Nm, and magnetic energy
    `stored_j` in J. The four state arrays have matching `prior_*` arrays at
    the left endpoints. Current and flux have columns ABCD. Integer `gates`
    and candidate `voltage` in V also have columns ABCD and are held fixed
    in each row. The uniform 50/100/200 ns grid is inferred from endpoints.
    An isolated single-row trace must provide a scalar `step_ns`.

    Optional `prior_gates` gives the four gate states immediately before the
    first row of a chunk. Optional `expected` supplies continuous ideal
    [ns, zero-based phase, new gate code] edges. Supply it for every chunk
    to compare against the full observed sequence, including any edge at
    the initial trace boundary only if `prior_gates` is also given there.

    Return bounds in ns, `step_ns`, `duration_s`, and the following:
    * `energies_j` and `powers_w` contain gross bridge input/return, net
      bridge input, conduction loss, terminal work, DC copper loss, torque
      work, flux work, stored energy change and conversion from flux work.
    * `closure_j` and `closure_w` contain residuals for the bridge
      (net input minus devices and terminal), electrical work (terminal
      minus copper and flux work), magnetic work (flux conversion minus
      torque), and total drive (electrical plus magnetic). `checks`
      records r47 bridge, total balance, and optional PWM timing checks.
    * `phase` gives ABCD minimum, peak and RMS current and extrema times.
      `torque` gives minimum and maximum torque, their times and mean torque.
    * `devices` gives ABCD conduction seconds, charge, peak and full-window
      RMS current, and fixed-drop conduction loss in J and W. D1 is the
      freewheel diode with the lower switch on, and D2 joins D1 in return.
    * `gates` gives the first and last included interval's states,
      `effective` edges in the window, and `errors_ns` and
      `max_delay_ns` when expected edges are available.

    Invalid values, discontinuities, and insufficient coverage raise
    ValueError. Missing required fields raise KeyError. Timing and energy
    failures appear in the returned checks.
    """
    start, end = float(start_ns), float(end_ns)
    if not (isfinite(start) and isfinite(end) and start < end):
        raise ValueError("invalid measurement window")

    chunks = iter(traces)
    first = next(chunks, None)
    if first is None:
        raise ValueError("no traces")
    second = None
    first_ns = np.asarray(first["ns"])
    if first_ns.ndim != 1 or not first_ns.size:
        raise ValueError("empty or invalid ns vector")
    if first_ns.size > 1:
        step = float(first_ns[1]) - float(first_ns[0])
    elif "step_ns" in first:
        step = float(first["step_ns"])
    else:
        second = next(chunks, None)
        second_ns = np.asarray(second["ns"]) if second is not None else np.array([])
        if second_ns.ndim != 1 or not second_ns.size:
            raise ValueError("single endpoint requires step_ns or a second chunk")
        step = float(second_ns[0]) - float(first_ns[0])
    if step not in STEPS:
        raise ValueError("invalid replay step")
    step = int(step)
    chunks = chain((first,) if second is None else (first, second), chunks)

    energies = {}
    devices = {}
    phase_square = np.zeros(4)
    extrema = {}
    observed, expected = [], []
    has_expected = "expected" in first
    first_gate = last_gate = previous_gates = previous_state = previous_end = None
    trace_start = float(first_ns[0]) - step

    for trace in chunks:
        ends = np.asarray(trace["ns"], dtype=float)
        if (
            ends.ndim != 1
            or not ends.size
            or not np.isfinite(ends).all()
            or not np.equal(ends, np.floor(ends)).all()
            or not np.all(np.diff(ends) == step)
            or (previous_end is not None and ends[0] != previous_end + step)
            or ("step_ns" in trace and float(trace["step_ns"]) != step)
        ):
            raise ValueError("noncontiguous or invalid replay endpoints")
        size = ends.size
        state = {
            key: _array(trace, key, (size, *shape)) for key, shape in STATE.items()
        }
        prior = {
            key: _array(trace, "prior_" + key, (size, *shape))
            for key, shape in STATE.items()
        }
        for key, atol in (
            ("amps", 1e-12),
            ("flux", 1e-12),
            ("nm", 1e-8),
            ("stored_j", 1e-10),
        ):
            if not np.allclose(state[key][:-1], prior[key][1:], rtol=0, atol=atol) or (
                previous_state is not None
                and not np.allclose(
                    previous_state[key], prior[key][0], rtol=0, atol=atol
                )
            ):
                raise ValueError(f"discontinuous {key}")
        if (prior["amps"] < 0).any() or (state["amps"] < 0).any():
            raise ValueError("negative phase current")

        gates = _array(trace, "gates", (size, 4))
        voltage = _array(trace, "voltage", (size, 4))
        candidate_voltage = np.where(
            gates == 3,
            BUS - 2 * SWITCH,
            np.where(gates == 0, -BUS - 2 * DIODE, -SWITCH - DIODE),
        )
        if not np.isin(gates, (0, 1, 3)).all() or not np.array_equal(
            voltage, candidate_voltage
        ):
            raise ValueError("invalid gate code or candidate voltage")
        if "prior_gates" in trace:
            initial = _array(trace, "prior_gates", (4,))
            if not np.isin(initial, (0, 1, 3)).all() or (
                previous_gates is not None
                and not np.array_equal(previous_gates, initial)
            ):
                raise ValueError("invalid prior_gates")
        else:
            initial = gates[0] if previous_gates is None else previous_gates
        old_gates = np.vstack((initial, gates[:-1]))
        for row, phase in zip(*np.nonzero(old_gates != gates), strict=True):
            observed.append([int(ends[row] - step), int(phase), int(gates[row, phase])])
        if has_expected != ("expected" in trace):
            raise ValueError("expected edges must be supplied for every chunk")
        if has_expected:
            ideal = np.asarray(trace["expected"], dtype=float)
            if not ideal.size:
                ideal = ideal.reshape(0, 3)
            if not (
                ideal.ndim == 2
                and ideal.shape[1] == 3
                and np.isfinite(ideal).all()
                and np.isin(ideal[:, 1], range(4)).all()
                and np.isin(ideal[:, 2], (0, 1, 3)).all()
            ):
                raise ValueError("invalid expected gate edge")
            expected.extend(ideal.tolist())

        previous_end = ends[-1]
        previous_state = {key: state[key][-1] for key in STATE}
        previous_gates = gates[-1]

        if ends[0] - step >= end or ends[-1] <= start:
            continue
        part, branches, square, times, currents, torque = _measurements(
            ends, start, end, step, prior, state, gates, voltage
        )
        for name, value in part.items():
            energies[name] = energies.get(name, 0.0) + value
        phase_square += square
        for device, stats in branches.items():
            if device not in devices:
                devices[device] = stats
                continue
            total = devices[device]
            for name in ("conduction_s", "charge_c", "square_a2s"):
                total[name] += stats[name]
            total["peak_a"] = np.maximum(total["peak_a"], stats["peak_a"])

        if first_gate is None:
            first_row = np.searchsorted(ends, start, side="right")
            first_gate = gates[first_row].astype(int).tolist()
        last_gate = (
            gates[min(np.searchsorted(ends, end), size - 1)].astype(int).tolist()
        )
        for name, values, minimize in (
            ("phase_min", currents, True),
            ("phase_peak", currents, False),
            ("torque_min", torque, True),
            ("torque_max", torque, False),
        ):
            value, time = _extrema(values, times, minimize)
            if name in extrema:
                previous_value, previous_time = extrema[name]
                take = value < previous_value if minimize else value > previous_value
                value = np.where(take, value, previous_value)
                time = np.where(take, time, previous_time)
            extrema[name] = value, time

    if trace_start > start or previous_end < end:
        raise ValueError("measurement window falls outside trace coverage")

    duration = (end - start) * 1e-9
    for device, stats in devices.items():
        stats["loss_j"] = stats["charge_c"] * DROPS[device]
        stats["loss_w"] = stats["loss_j"] / duration
        stats["rms_a"] = np.sqrt(stats.pop("square_a2s") / duration)
        devices[device] = {key: value.tolist() for key, value in stats.items()}
    energies["device"] = sum(sum(stats["loss_j"]) for stats in devices.values())
    energies["net_input"] = energies["incoming"] - energies["returned"]
    energies["converted_flux"] = energies["flux_work"] - energies["stored_change"]
    closure = {
        "bridge": energies["net_input"] - energies["device"] - energies["terminal"],
        "electrical": energies["terminal"] - energies["copper"] - energies["flux_work"],
        "magnetic": energies["converted_flux"] - energies["converted_torque"],
    }
    closure["total"] = closure["electrical"] + closure["magnetic"]
    effective = [edge for edge in observed if start <= edge[0] < end]
    errors = max_delay = sequence = timing = None
    if has_expected:
        ordered = sorted(expected)
        sequence = len(observed) == len(ordered) and all(
            actual[1:] == ideal[1:]
            for actual, ideal in zip(observed, ordered, strict=True)
        )
        if sequence:
            errors = [
                actual[0] - ideal[0]
                for actual, ideal in zip(observed, ordered, strict=True)
                if start <= actual[0] < end
            ]
            max_delay = max(errors, default=0.0)
        timing = sequence and all(
            -1e-5 <= error <= min(step, CONFIG["checks"]["timing_ns"]) + 1e-5
            for error in errors
        )

    minimum, min_time = extrema["phase_min"]
    peak, peak_time = extrema["phase_peak"]
    torque_min, torque_min_time = extrema["torque_min"]
    torque_max, torque_max_time = extrema["torque_max"]
    return {
        "start_ns": start,
        "end_ns": end,
        "step_ns": step,
        "duration_s": duration,
        "energies_j": {name: float(value) for name, value in energies.items()},
        "powers_w": {name: float(value / duration) for name, value in energies.items()},
        "closure_j": {name: float(value) for name, value in closure.items()},
        "closure_w": {name: float(value / duration) for name, value in closure.items()},
        "checks": {
            "bridge": bool(abs(closure["bridge"]) < 1e-9),
            "energy": bool(
                abs(closure["total"]) / duration <= CONFIG["checks"]["energy_w"]
            ),
            "gate_sequence": sequence,
            "timing": timing,
        },
        "phase": {
            "min_a": minimum.tolist(),
            "min_ns": min_time.tolist(),
            "peak_a": peak.tolist(),
            "peak_ns": peak_time.tolist(),
            "rms_a": np.sqrt(phase_square / duration).tolist(),
        },
        "torque": {
            "min_nm": float(torque_min),
            "min_ns": float(torque_min_time),
            "max_nm": float(torque_max),
            "max_ns": float(torque_max_time),
            "mean_nm": float(energies["converted_torque"] / (duration * OMEGA)),
        },
        "devices": devices,
        "gates": {
            "first": first_gate,
            "last": last_gate,
            "effective": effective,
            "errors_ns": errors,
            "max_delay_ns": max_delay,
        },
    }
