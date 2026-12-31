"""Audit H on frozen all-phase fields. No FE solves or writes to case directories."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from srmapp.drive.joint import (
    LIMIT,
    PERIODIC_TOL,
    VOLTAGE,
    ZERO,
    joint_stroke,
    map_values,
)
from srmcore.maps.stroke import _pole_data
from srmcore.mesh import mesh_at_angle
from srmcore.physics.build import machine_problem
from srmcore.physics.winding import phase_winding

from .coupled import (
    _tables,
    at_point,
    converter,
    phase_limits,
    turns_scale,
    winding_map,
)
from .models import OUT, ROOT, build_machine_mesh, describe, digest, load_models, read

PITCH = math.pi / 3
NAMES = "ABCD"
TOP = 18961.8
ROAD = (300 * 9.81 * 0.015 + 0.5 * 1.20 * 0.55 * (150 / 3.6) ** 2) * (150 / 3.6) / 0.93
DATA = ROOT / "docs/validation/drive-lab/feasibility"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rms(values):
    return np.sqrt(np.mean(values**2, axis=0))


def align(values):
    n, q = values.shape
    require(q == 4 and n % q == 0, "expected four phases and a complete pitch")
    return np.stack([np.roll(values[:, j], -j * (n // q)) for j in range(q)], axis=1)


def reframe(values, inverse=False):
    """Shift the origin by 15 degrees and cycle every circuit axis once."""
    n = len(values)
    require(n % 4 == 0 and values.shape[1:] in ((4,), (4, 4)), "wrong axis length")
    direction = 1 if inverse else -1
    shifts = [direction * (n // 4)] + [direction] * (values.ndim - 1)
    return np.roll(values, shifts, axis=tuple(range(values.ndim)))


def verify_relabel(original, shifted):
    error = np.abs(original - reframe(shifted, inverse=True)).max()
    require(error <= 1e-4, f"relabel changed current by {error} A")
    return error


def signed_symmetry(signs):
    products = np.asarray(signs) * np.roll(signs, -1)
    return np.all(products == products[0])


def classify(powers, valid, extra=0.0):
    w = np.asarray(powers) - extra
    if not valid or w.shape != (3,) or not np.isfinite(w).all() or np.ptp(w) > 50:
        return "unresolved"
    if min(w) > 30000:
        return "pass"
    return "miss" if max(w) <= 30000 else "unresolved"


def validate_field(raw, count):
    for key, shape in {"angles": (), "torque": (), "currents": (4,), "psi": (4,), "l_inc": (4, 4)}.items():
        a = raw[key]
        require(a.shape == (count, *shape) and np.isfinite(a).all(), f"incomplete {key}")
    expected = np.arange(count) * PITCH / count
    require(np.allclose(raw["angles"], expected, atol=1e-12, rtol=0), "incomplete pitch")
    L = raw["l_inc"]
    error = np.max(np.abs(L - L.swapaxes(1, 2)))
    require(error <= 1e-10, "incremental inductance reciprocity failed")
    return error


def pole_rows(model, motor):
    _, machine, w, _ = model.design(motor["mm"])
    static = build_machine_mesh(model.ref)
    mesh = mesh_at_angle(static, 0.0)
    phase, signs = _pole_data(static, 8)
    ref = machine_problem(mesh, model.ref).winding
    actual = phase_winding(mesh, w.turns, w.paths)
    require(tuple(NAMES) == ref.circuits == actual.circuits == tuple(model.raw.circuits), "circuit order")
    scale = turns_scale(machine, w)
    require(np.allclose(ref.matrix * scale, actual.matrix, rtol=1e-12, atol=0), "winding scale")
    rows = []
    for k, (j, sign) in enumerate(zip(phase, signs, strict=True)):
        sides = {info.sign: name for name, info in mesh.coils.items() if info.pole == k}
        require(set(sides) == {-1, 1}, "missing coil side")
        for polarity, name in sides.items():
            values = actual.matrix[actual.coil_sides.index(name)]
            require(np.count_nonzero(values) == 1 and np.sign(values[j]) == polarity, "side polarity")
        rows.append(
            {
                "pole": k,
                "angle_deg": 45 * k,
                "column": j,
                "phase": NAMES[j],
                "ccw_sign": sign,
                "cw_sign": -sign,
                "ccw_region": sides[sign],
                "cw_region": sides[-sign],
                "reference_turns": model.ref.machine.turns_per_pole,
                "current_scale": scale,
            }
        )
    print("Signed winding repeats under one pole rotation up to reversal:", signed_symmetry(signs))
    return rows


def snapshot(path):
    with np.load(path, allow_pickle=False) as data:
        return dict(data)


def write_table(directory, name, rows):
    with (directory / (name + ".csv")).open("w", newline="", encoding="utf8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def replay(table, raw, r, strength, rotate=False):
    ctrl = r["control"]
    arrays = [raw[k] for k in ("psi", "currents", "l_inc")]
    if rotate:
        arrays = [reframe(x) for x in arrays]
    return joint_stroke(
        table,
        raw["angles"],
        *arrays,
        rpm=r["rpm"],
        bus_voltage=r["bus"],
        resistance=r["resistance"],
        theta_on=math.radians(ctrl["on_deg"]),
        theta_off=math.radians(ctrl["off_deg"]),
        strength=strength,
    )


def phase_stats(identity, amps, motor, ctrl, mode=None):
    n = len(amps)
    aligned = align(amps)
    require(np.allclose(rms(amps), rms(aligned), atol=1e-10, rtol=0), "RMS changed on shift")
    grid = np.arange(n) * 60 / n
    on, off = ctrl["on_deg"], ctrl["off_deg"]
    rows = []
    for j, phase in enumerate(NAMES):
        current = aligned[:, j]
        value = rms(current)
        # The coarse field grid need not include the exact pulse edges.
        edges = np.interp([on, off], grid, current, period=60)
        rows.append(
            dict(
                **identity,
                phase=phase,
                column=j,
                rms_a=value,
                peak_a=max(current),
                dc_w=motor["resistance"] * value**2,
                j_a_mm2=value / (motor["area_mm2"] * motor["paths"]),
                on_a=edges[0],
                off_a=edges[1],
                rail=None if mode is None else np.mean(mode[:, j] == VOLTAGE),
                clamp=None if mode is None else np.mean(mode[:, j] == LIMIT),
                zero=None if mode is None else np.mean(mode[:, j] == ZERO),
            )
        )
    return rows


def field_coupling(raw, table, label):
    # psi - own is the all-phase correction, including saturation and map error.
    # In a zero-current phase it measures flux linked from the other circuits.
    own, _ = map_values(table, raw["angles"], raw["currents"])
    offset = align(raw["psi"] - own)
    L = raw["l_inc"]
    mutual = align(np.stack([L[:, j, (j + 1) % 4] for j in range(4)], axis=1))
    self_l = align(np.diagonal(L, axis1=1, axis2=2))
    center = len(L) // 2  # 30 mechanical degrees in each local phase frame
    aligned = align(raw["currents"])
    rows = []
    for j in range(4):
        rows.append(
            dict(
                **label,
                phase=NAMES[j],
                next_phase=NAMES[(j + 1) % 4],
                correction_rms_mwb=1000 * rms(offset[:, j]),
                correction_min_mwb=1000 * offset[:, j].min(),
                correction_max_mwb=1000 * offset[:, j].max(),
                current_at_30deg_a=aligned[center, j],
                correction_at_30deg_mwb=1000 * offset[center, j],
                next_mutual_at_30deg_uh=1e6 * mutual[center, j],
                next_mutual_min_uh=1e6 * mutual[:, j].min(),
                next_mutual_mean_uh=1e6 * mutual[:, j].mean(),
                next_mutual_max_uh=1e6 * mutual[:, j].max(),
                self_mean_uh=1e6 * self_l[:, j].mean(),
            )
        )
    return rows


def check_grid(model, motor, r, raw, data, n):
    c = r["control"]
    _, _, w, _ = model.design(motor["mm"])
    table = _tables(winding_map(model.raw, model.ref, w), PITCH, c["cap_a"], n + 1)
    amps, mode, psi, end, applied = [
        data[f"{k}_{n}"] for k in ("amps", "mode", "psi", "end_psi", "applied_v")
    ]
    for a in (amps, mode, psi, applied):
        require(a.shape == (n, 4) and np.isfinite(a).all(), "bad dense array")
    require(end.shape == (4,) and np.isfinite(end).all(), "missing terminal flux")
    dt = 60 / (6 * r["rpm"] * n)
    flux = np.diff(np.vstack((psi, end)), axis=0)
    voltage = flux / dt + amps * w.resistance
    require(np.allclose(voltage, applied, atol=1e-8, rtol=0), "reconstructed voltage")
    switching = converter(voltage, amps, mode, c, r["bus"])
    current = phase_limits(model, amps, c["cap_a"])
    closure = np.max(np.abs(end - psi[0]))
    tol = PERIODIC_TOL * max(float(table.psi[:, -1].max()), 1e-12)
    loop = math.fsum((flux * 0.5 * (amps + np.roll(amps, -1, axis=0))).flat) / (n * dt)
    step = r[f"steps{n}"]
    require(math.isclose(current["dc_w"], step["dc_w"], abs_tol=1e-6), "winding loss")
    full = replay(table, raw, r, 1)
    off = replay(table, raw, r, 0)
    shifted = replay(table, raw, r, 1, rotate=True)
    require(
        off.valid and not off.beyond and shifted.valid and not shifted.beyond, "invalid diagnostic replay"
    )
    require(np.ptp(align(off.current), axis=1).max() < 1e-4, "asymmetric map-only replay")
    require(np.allclose(full.theta, np.arange(n) * PITCH / n, rtol=0, atol=1e-12), "dense angle spacing")
    require(
        np.array_equal(full.mode, mode)
        and np.allclose(full.psi, psi, rtol=0, atol=1e-10)
        and np.allclose(full.end_psi, end, rtol=0, atol=1e-10),
        "dense replay mismatch",
    )
    error = np.max(np.abs(full.current - amps))
    require(error <= 1e-6, "replay changed amps")
    relabel = verify_relabel(amps, shifted.current)
    inverse = reframe(shifted.current, inverse=True)
    valid = bool(
        full.valid
        and full.converged
        and not full.beyond
        and switching["modes_ok"]
        and current["current_ok"]
        and closure <= tol
    )
    require(valid == step["valid"], "dense validity disagreement")
    require(
        np.allclose(rms(amps), step["rms_a"], rtol=0, atol=1e-8)
        and math.isclose(current["device_a"], step["device_a"], abs_tol=1e-8),
        "saved current mismatch",
    )
    phases = rms(amps)
    loss = w.resistance * phases**2
    aligned = align(amps)
    spans = np.ptp(aligned, axis=1)
    local = np.arange(n) * 60 / n
    max_row = int(np.argmax(spans))
    on = round(c["on_deg"] * n / 60)
    end_exclusive = round(c["off_deg"] * n / 60)
    pulse = (np.arange(n) - on) % n < end_exclusive - on
    overlap = (np.arange(n) - on) % n < end_exclusive - on - n // 4
    summary = {
        "valid": valid,
        "periodic": full.converged,
        "clipped_tail": full.beyond,
        "dt_s": dt,
        "closure_wb": closure,
        "tolerance_wb": tol,
        "min_v": voltage.min(),
        "max_v": voltage.max(),
        "rail_error_v": switching["max_rail_error_v"],
        "modes_ok": switching["modes_ok"],
        "device_a": current["device_a"],
        "peak_headroom_a": 170 - current["device_a"],
        "j_margin_a_mm2": 20 - current["max_j_a_mm2"],
        "rail": switching["rail_fraction"],
        "clamp": switching["clamped_fraction"],
        "loop_w": loop,
        "loop_delta_w": loop - step["loop_w"],
        "rms_span_a": np.ptp(phases),
        "span_over_mean": np.ptp(phases) / phases.mean(),
        "loss_max_min": loss.max() / loss.min(),
        "loss_max_mean": loss.max() / loss.mean(),
        "hottest": NAMES[np.argmax(loss)],
        "hotspot_minus_mean_w": loss.max() - loss.mean(),
        "off_rms_span_a": np.ptp(rms(off.current)),
        "off_aligned_span_a": np.ptp(align(off.current), axis=1).max(),
        "replay_error_a": error,
        "relabel_error_a": relabel,
        "relabel_rms_error_a": np.max(np.abs(rms(inverse) - phases)),
        "relabel_dc_delta_w": w.resistance * np.sum(inverse**2) / n - loss.sum(),
        "relabel_flux_error_wb": np.max(abs(reframe(shifted.psi, True) - psi)),
        "relabel_mode_changes": np.count_nonzero(reframe(shifted.mode, True) != mode),
        "max_aligned_span_a": spans[max_row],
        "at_deg": local[max_row],
        "pulse_span_mean_a": spans[pulse].mean(),
        "decay_span_mean_a": spans[~pulse].mean(),
        "early_overlap_span_mean_a": spans[overlap].mean(),
    }
    return summary, table, amps, mode


def check_case(base, motor, folder, result, output):
    r = dict(result, resistance=motor["resistance"])
    rpm, count = r["rpm"], r["count"]
    label = {"rpm": rpm, "positions": count}
    key = digest(["coupled-1", motor, 295, float(rpm), count, 0, 1.0])
    request = read(folder / "request.json")
    require(
        r["id"] == motor["id"]
        and r["bus"] == 295
        and count in (52, 104)
        and key == r["cache"] == request["cache"]
        and request["control"]
        == r["control"]
        == next(x for x in request["screen"]["controls"] if not x.get("rejected")),
        "case identity",
    )
    for file in ("field.json", "loss.json"):
        require(all(r[k] == v for k, v in read(folder / file).items()), f"inconsistent {file}")
    model = at_point(base, motor, 295, rpm)
    raw = snapshot(folder / "field.npz")
    data = snapshot(folder / "dense.npz")
    rec = validate_field(raw, count)
    ctrl = r["control"]
    sampled = phase_limits(model, raw["currents"], ctrl["cap_a"])
    valid = (
        r["strength"] == 1
        and r["settled"]
        and 1 <= r["passes"] <= 8
        and 0 <= r["change"] < 0.005
        and 0 <= r["residual"] < 0.01
        and sampled["current_ok"]
    )
    field = math.fsum(raw["torque"]) / count * rpm * math.pi / 30
    converted = [field]
    output["phases"].extend(phase_stats(dict(**label, steps=count), raw["currents"], motor, ctrl))
    currents = []
    for n in (360, 720):
        diag, table, amps, mode = check_grid(model, motor, r, raw, data, n)
        valid = valid and diag["valid"]
        converted.append(diag["loop_w"])
        identity = dict(**label, steps=n)
        output["diagnostics"].append(dict(**identity, reciprocity_error_h=rec, **diag))
        phases = phase_stats(identity, amps, motor, ctrl, mode)
        output["phases"].extend(phases)
        dc = sum(v["dc_w"] for v in phases)
        require(math.isclose(dc, r[f"steps{n}"]["dc_w"], abs_tol=1e-6), "phase sum")
        currents.append(amps)
    output["coupling"].extend(field_coupling(raw, table, label))
    iron = math.fsum(r["regions_w"].values())
    drag = r["mechanical_w"]
    # The evaluator closes its torque loop at the initial flux. Keep the actual
    # terminal-step work as an independent residual against that convention.
    nominal = np.asarray(r["shaft_w"])
    require(math.isclose(iron, r["iron_w"]) and abs(nominal[0] + iron + drag - field) < 1e-6, "field balance")
    require(np.max(np.abs(np.asarray(converted) - iron - drag - nominal)) < 1, "flux work")
    require(
        abs(r["input_w"] - field - dc) < 1e-6 and abs(nominal[0] + r["total_loss_w"] - r["input_w"]) < 1e-6,
        "input balance",
    )
    extra = iron * max(r["cut_edge_rel"])
    worst = min(nominal) - extra
    require(valid == r["valid"], "case validity disagreement")
    require(
        classify(nominal, valid, extra) == classify(np.asarray(converted) - iron - drag, valid, extra),
        "terminal flux changed the adjusted gate",
    )
    output["power"].append(
        dict(
            **label,
            bus_v=295,
            passes=r["passes"],
            valid=valid,
            on_deg=ctrl["on_deg"],
            off_deg=ctrl["off_deg"],
            cap_a=ctrl["cap_a"],
            continuous=ctrl["continuous"],
            em_nm=field * 30 / (math.pi * rpm),
            shaft_nm=nominal[0] * 30 / (math.pi * rpm),
            field_em_w=field,
            dc_w=dc,
            iron_w=iron,
            drag_w=drag,
            input_w=field + dc,
            ideal_link_a=(field + dc) / 295,
            field_w=nominal[0],
            loop360_w=nominal[1],
            loop720_w=nominal[2],
            spread_w=np.ptp(nominal),
            cut_extra_w=extra,
            adjusted_field_w=nominal[0] - extra,
            adjusted360_w=nominal[1] - extra,
            adjusted720_w=nominal[2] - extra,
            nominal_margin_w=min(nominal) - 30000,
            adjusted_margin_w=worst - 30000,
            road_margin_w=worst - ROAD if rpm == TOP else None,
            nominal=classify(nominal, valid),
            adjusted=classify(nominal, valid, extra),
            key=key,
        )
    )
    return currents


def comparison(label, first, second):
    # Compare coincident samples for waveform differences, but integrate
    # each whole pitch on its own native grid for the RMS comparison.
    stride = len(second) // len(first)
    return dict(
        comparison=label,
        max_wave_delta_a=np.max(abs(first - second[::stride])),
        max_phase_rms_delta_a=max(abs(rms(first) - rms(second))),
        **{p + "_delta_a": v for p, v in zip(NAMES, rms(second) - rms(first), strict=True)},
    )


def audit(archive, shift):
    motor = next(m for m in read(DATA / "motors.json") if m.get("id") == "H-7.0")
    require((OUT / "plan").is_dir(), "use the completed private study as OUT")
    base = load_models()["H"]
    require(json.loads(json.dumps(describe(base, "H", 6.9999, None))) == motor, "motor mismatch")
    model = at_point(base, motor, 295, TOP)
    tables = {
        "poles": pole_rows(model, motor),
        "phases": [],
        "power": [],
        "diagnostics": [],
        "coupling": [],
        "resolution": [],
        "hashes": [],
    }
    results = [read(DATA / "shift-check/result.json")]
    results.extend(
        x
        for x in read(DATA / "coverage.json")["coupled"]
        if x["id"] == "H-7.0" and x["bus"] == 295 and x["rpm"] >= 14000
    )
    key = digest(["coupled-1", motor, 295, TOP, 52, 0, 1.0])
    top = OUT / "coupled" / f"H-7.0-295-18961.8-{key[:10]}" / "result.json"
    high = read(top)
    require(high["cache"] == key and high["rpm"] == TOP, "wrong top speed result")
    results.append(high)
    waves = {}
    for r in results:
        rpm, count = r["rpm"], r["count"]
        root = {14708: shift, TOP: OUT}.get(rpm, archive)
        folder = next((root / "coupled").glob(f"H-7.0-295-*-{r['cache'][:10]}"))
        require(read(folder / "result.json") == r, "archived result differs")
        for file in sorted(folder.iterdir()):
            if file.suffix in (".npz", ".json"):
                tables["hashes"].append(
                    {
                        "rpm": rpm,
                        "positions": count,
                        "file": file.name,
                        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                    }
                )
        print(rpm, count, flush=True)
        a, b = check_case(base, motor, folder, r, tables)
        waves[rpm, count] = b
        tables["resolution"].append(comparison(f"{rpm:g} rpm {count} positions: 720 vs 360", a, b))
    controls = [x["control"] for x in results if x["rpm"] == 14000]
    require(len(controls) == 2 and controls[0] == controls[1], "field pair controls differ")
    tables["resolution"].append(
        comparison("14000 rpm 720 steps: 104 vs 52", waves[14000, 52], waves[14000, 104])
    )
    points = {p["rpm"]: p for p in tables["power"]}
    anchors = [14851.2, 19890]
    require(all(points[v]["valid"] for v in anchors), "unresolved anchor")
    torque = np.interp(TOP, anchors, [points[v]["shaft_nm"] for v in anchors])
    predicted = torque * TOP * math.pi / 30
    tables["comparison"] = [
        {
            "rpm": TOP,
            "road_demand_w": ROAD,
            "old_interpolated_nm": torque,
            "old_interpolated_w": predicted,
            "new_minus_old_w": points[TOP]["field_w"] - predicted,
        }
    ]
    return tables, waves, results[-1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--shift", type=Path, required=True)
    p.add_argument("--dest", type=Path, required=True)
    args = p.parse_args()
    tables, waves, result = audit(args.archive, args.shift)
    args.dest.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        write_table(args.dest, name, rows)
    (args.dest / "result.json").write_text(json.dumps(result, allow_nan=False, indent=1) + "\n")
    plot(args.dest, waves, tables)


def plot(dest, waves, tables):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .plots import PALETTE

    colors = [PALETTE[k] for k in ("H", "O", "E", "F")]
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.5), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.08, right=0.975, bottom=0.105, top=0.80, hspace=0.3, wspace=0.12)
    fig.text(0.08, 0.927, "Where the phase currents diverge", fontsize=20, weight="bold")
    fig.text(
        0.08,
        0.88,
        "Study H   •   295 V   •   720 steps per 60° mechanical pitch   •   Full coupling",
        fontsize=12,
    )
    for col, rpm in enumerate([14708, TOP]):
        row = next(x for x in tables["power"] if x["rpm"] == rpm)
        amps = waves[rpm, 52]
        for i, data in enumerate((amps, align(amps))):
            ax = axes[i, col]
            theta = np.arange(len(data)) * 60 / len(data)
            if i:
                ax.axvspan(row["on_deg"], row["off_deg"], color="#e7e5d9", zorder=-1)
                ax.set_xlabel("Local mechanical angle (°)")
            for j, phase in enumerate(NAMES):
                ax.plot(theta, data[:, j], label=phase, color=colors[j], lw=1.95)
            ax.set_xlim(0, 60)
            ax.set_ylim(-2, 135)
            ax.set_title(f"{rpm:,.1f} rpm  /  " + ("aligned" if i else "as stored"), loc="left")
            if not col:
                ax.set_ylabel("Phase current (A)")
    fig.legend(
        *axes[0, 0].get_legend_handles_labels(),
        ncol=4,
        loc="upper right",
        bbox_to_anchor=(0.98, 0.974),
        frameon=False,
    )
    fig.text(
        0.08,
        0.022,
        "Lower panels undo the 15° delay per phase. Shading marks the commanded firing window.",
        fontsize=10,
    )
    fig.savefig(dest / "currents.png", dpi=155)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(12.8, 5.6))
    fig.subplots_adjust(left=0.09, right=0.98, bottom=0.21, top=0.77)
    fig.text(0.09, 0.90, "DC winding loss by phase", fontsize=20, weight="bold")
    fig.text(
        0.09,
        0.83,
        "Study H   •   295 V   •   120 °C resistance   •   720 steps   •   52 field positions",
        fontsize=12,
    )
    speeds = [14000, 14708, 14851.2, TOP, 19890]
    x = np.arange(len(speeds))
    for j, phase in enumerate(NAMES):
        values = [
            next(
                s["dc_w"]
                for s in tables["phases"]
                if s["rpm"] == rpm and s["positions"] == 52 and s["steps"] == 720 and s["phase"] == phase
            )
            for rpm in speeds
        ]
        bars = ax.bar(x + (j - 1.5) * 0.21, values, width=0.193, label=phase, color=colors[j])
        ax.bar_label(bars, fmt="%.0f", fontsize=9, padding=3)
    ax.set_ylim(0, 720)
    ax.set_ylabel("DC loss per phase (W)")
    ax.set_xticks(x, [f"{n:,}" for n in speeds])
    ax.set_xlabel("Motor speed (rpm)")
    fig.legend(ncol=4, loc="upper right", bbox_to_anchor=(0.98, 0.966), frameon=False)
    fig.text(
        0.09,
        0.032,
        "Discrete operating points. Bars show heat input at equal path sharing. Temperature and switch losses remain open.",
        fontsize=10,
    )
    fig.savefig(dest / "losses.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    main()
