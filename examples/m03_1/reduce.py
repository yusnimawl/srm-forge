"""Replay paired commands, reconcile magnetic work and export only compact evidence."""

import math
import time
from collections import Counter

import numpy as np

from .common import (
    BASE,
    CACHE,
    OUT,
    D,
    batch,
    digest,
    read,
    require,
    save,
    sha,
    table,
    write,
)
from .pairs import check_files, next_case, seal
from .profile import source, verify
from .registration import CASES, DOG, FAMILIES, NOMINAL, check, key


def close(a, b, reason):
    require(math.isclose(a, b, abs_tol=1e-5, rel_tol=1e-9), reason)


def grid_check(path):
    """Replay only the known 90 choices. No optimization or fallback FE."""
    from examples.drive_lab.controls import Model, verify_map
    from examples.drive_lab.maps import finalists, fixed
    from examples.drive_lab.search import candidates
    from srmapp.evaluate import cached_raw_map
    from srmapp.turns import turns_scale

    expected = read(D.parent / "results.json")["grid"]["rows"]
    lookup = {(r["section"], r["mm"], r["fraction"]): r for r in expected}
    models = {}
    for section, shape, mm in finalists():
        inputs, ref, w = fixed(shape, mm)
        raw = cached_raw_map(
            ref,
            w.current * turns_scale(ref.machine, w),
            n_angles=20,
            n_currents=7,
            cache_dir=BASE / "runs/drive-lab/cache",
        )
        if raw is None or raw.filled.any():
            continue
        verify_map(raw, ref, w)
        models[section] = Model(inputs, ref, raw)
    rows = []
    for (name, mm, f), mass in candidates(models):
        model = models[name]
        old = lookup[(name, mm, f)]
        current = model.evaluate(mm, f)
        close(old["kg"], mass, "mass")
        rows.append(
            {
                **old,
                "replayed_kw": current["min_em_kw"],
                "delta_w": (current["min_em_kw"] - old["kw"]) * 1000,
                "map": model.raw.design_hash,
                "peak_a": max(p["peak_a"] for p in current["points"]),
                "max_j_a_mm2": max(p["j_rms"] for p in current["points"]),
            }
        )
    if rows:
        save(path / "grid.csv", rows)
    write(
        path / "grid.json",
        {
            "source": sha(D.parent / "results.json"),
            "replayed": len(rows),
            "missing_sections": sorted({r["section"] for r in expected} - set(models)),
            "worst_abs_w": max((abs(r["delta_w"]) for r in rows), default=None),
        },
    )


def power_balance(arrays, n, hz, resistance):
    """Integrate closed work and independently use reconstructed terminal voltage.

    The drive stores start-current resistive drops. Midpoint the current on the emf
    term. Keep the endpoint mismatch separate from artificial closure of the loop.
    """
    i = arrays[f"amps_{n}"]
    psi = arrays[f"psi_{n}"]
    end = arrays[f"end_psi_{n}"]
    voltage = arrays[f"applied_v_{n}"]
    mid = (i + np.roll(i, -1, axis=0)) * 0.5
    closed = hz * np.sum(mid * (np.roll(psi, -1, axis=0) - psi))
    terminal = np.sum(mid * (voltage - resistance * i)) / n
    gap = hz * np.dot(mid[-1], end - psi[0])
    close(closed + gap, terminal, "terminal energy")
    return {
        "steps": n,
        "closed_w": float(closed),
        "terminal_em_w": float(terminal),
        "endpoint_w": float(gap),
        "peak_a": float(i.max()),
        "min_a": float(i.min()),
        "max_rms_a": float(np.sqrt(np.mean(i * i, axis=0)).max()),
        "dc_w": float(np.sum(i * i) * resistance / n),
        "max_voltage_v": float(np.max(abs(voltage))),
    }


def request(folder, case, data, base, solver):
    section, bus, rpm, rank, n = case
    motor = data[section + "-7.0"]
    req = read(folder / "request.json")
    record = read(folder / "result.json")
    ctrl = req["control"]
    fraction = 0.9 if (rpm == 1768 and n == 104) else 1.0
    identity = digest(["coupled-1", motor, bus, float(rpm), n, rank, fraction])
    screen = req["screen"]
    require(
        identity == req["cache"] == record["cache"]
        and (screen["id"], screen["bus"], screen["rpm"]) == (motor["id"], bus, rpm)
        and ctrl == [c for c in screen["controls"] if not c.get("rejected")][rank],
        "request identity",
    )
    model = solver.at_point(base[section], motor, bus, rpm)
    family = f"{model.ref.machine.n_stator_poles}/{motor['rotor']}"
    layouts = read(OUT / "drive/layouts.json")
    layout = "dog" if rpm == DOG else "18-14.3" if rpm == NOMINAL else "motor only"
    common = {
        "duty": layouts["duty"],
        "drive": layouts["ratios_shifts"].get(layout),
        "converter": "ideal phase limiter with 420 V / 20 kHz ripple screen",
        "motor": digest(motor),
        "case": motor["case_hash"],
        "motor_hash": motor["motor_hash"],
        "stack_mm": motor["mm"],
        "resistance_ohm": motor["resistance"],
        "ref": motor["reference"],
        "on_deg": ctrl["on_deg"],
        "off_deg": ctrl["off_deg"],
        "cap_a": ctrl["cap_a"],
        "winding_c": model.inputs.requirements.winding_temperature_c,
        "bus_v": bus,
        "rpm": rpm,
        "loss": "shared field iron and drag",
        "n": n,
        "mesh": model.ref.mesh.model_dump(mode="json"),
        "control": digest(ctrl),
    }
    close(common["winding_c"], 120, "temperature")
    meta = {
        "id": motor["id"],
        "lineage": "O/F" if section in "OF" else section,
        "family": family,
        "layout": layout,
        "bus_v": bus,
        "rpm": rpm,
        "rank": rank,
        "n": n,
        "cache": identity,
        "point": digest(common),
        "mesh": model.ref.mesh.preset,
        "mesh_refinement": "unknown",
        "device_rms": "unknown",
        "hot_10s": "unknown",
        "physical": "open",
        "kg": motor["kg"],
        "motor_hash": motor["motor_hash"],
        "on_deg": ctrl["on_deg"],
        "off_deg": ctrl["off_deg"],
        "cap_a": ctrl["cap_a"],
    }
    return common, meta, record, ctrl, model, motor


def evaluate(folder, case, data, base, solver, archive=None):
    common, row, r, ctrl, model, motor = request(folder, case, data, base, solver)
    row["source"] = "archive" if archive else "new"
    row["passes"] = r.get("passes")
    row["settled"] = r.get("settled", False)
    row["error"] = r.get("error", "")
    row["valid"] = False
    row["gate"] = "unresolved"
    row["change"] = r.get("change")
    row["residual"] = r.get("residual")
    evidence = {
        "scenario": common,
        "raw": {
            p.name: sha(p)
            for p in sorted(folder.iterdir())
            if p.suffix in (".json", ".npz")
        },
    }
    if not row["settled"]:
        return row, evidence, []
    n = row["n"]
    rpm = row["rpm"]
    hz = rpm * motor["rotor"] / 60
    field = read(folder / "field.json")
    loss = read(folder / "loss.json")
    require(
        field["cache"] == r["cache"]
        and field["count"] == n
        and field["control"] == ctrl
        and field["strength"] == 1
        and 1 <= r["passes"] <= 8
        and 0 <= r["change"] < 0.005
        and 0 <= r["residual"] < 0.01
        and field["settled"],
        "coupling",
    )
    close(loss["iron_w"], sum(loss["regions_w"].values()), "iron")
    with np.load(folder / "field.npz") as f:
        raw = dict(f)
    require(
        all(np.isfinite(x).all() for x in raw.values())
        and raw["currents"].shape == (n, motor["phases"])
        and np.allclose(
            raw["angles"],
            np.arange(n) * 2 * np.pi / (motor["rotor"] * n),
            atol=1e-12,
            rtol=0,
        ),
        "grid",
    )
    em = float(raw["torque"].mean() * solver.omega(rpm))
    close(em, r["field_w"], "torque")
    t = time.monotonic()
    seed = solver.initial(
        model, np.arange(360) * 2 * np.pi / (360 * motor["rotor"]), ctrl
    )
    fast = solver.phase_limits(model, seed.currents, ctrl["cap_a"])
    fast_w = seed.em_nm * solver.omega(rpm)
    close(fast_w, field["map_w"], "fast")
    row["map_replay_s"] = round(time.monotonic() - t, 4)
    sampled = solver.phase_limits(model, raw["currents"], ctrl["cap_a"])
    audits = []
    with np.load(folder / "dense.npz") as dense:
        for steps in (360, 720):
            values, arrays = solver.dense(model, raw, ctrl, steps)
            for name, array in arrays.items():
                require(
                    np.allclose(array, dense[f"{name}_{steps}"], atol=1e-8, rtol=1e-9),
                    "dense drift " + name,
                )
            flow = power_balance(dense, steps, hz, motor["resistance"])
            close(flow["closed_w"], values["loop_w"], "loop")
            close(flow["dc_w"], values["dc_w"], "copper")
            close(flow["peak_a"], values["peak_a"], "amps")
            audits.append(
                {
                    "cache": row["cache"],
                    **flow,
                    "terminal_minus_field_w": flow["terminal_em_w"] - em,
                    "periodic": values["periodic"],
                    "valid": values["valid"],
                    "beyond": values["beyond"],
                    "modes_ok": values["modes_ok"],
                    "device_est_a": values["device_a"],
                    "max_j_a_mm2": values["max_j_a_mm2"],
                }
            )
    valid = sampled["current_ok"] and all(v["valid"] for v in audits)
    require(valid == r["valid"], "validity drift")
    debit = loss["iron_w"] + loss["mechanical_w"]
    estimates = [em - debit, *[v["closed_w"] - debit for v in audits]]
    for x, y in zip(estimates, r["shaft_w"], strict=True):
        close(x, y, "shaft")
    close(estimates[0] + r["total_loss_w"], r["input_w"], "bookkeeping")
    if archive:
        close(float(archive["field_shaft_w"]), estimates[0], "published")
        require(
            archive["gate"] == r["gate"] and archive["cache"] == r["cache"], "archive"
        )
    require(solver.verdict(estimates, valid) == r["gate"], "gate")
    valid = valid and fast["current_ok"]
    row.update(
        valid=valid,
        gate=solver.verdict(estimates, valid),
        field_s=r["seconds_field"],
        loss_s=loss["seconds_loss"],
        fast_em_w=fast_w,
        fast_shaft_w=fast_w - debit,
        field_em_w=em,
        field_shaft_w=estimates[0],
        loop360_shaft_w=estimates[1],
        loop720_shaft_w=estimates[2],
        spread_w=float(np.ptp(estimates)),
        step_delta_w=estimates[2] - estimates[1],
        min_cut_w=min(estimates) - loss["iron_w"] * max(loss["cut_edge_rel"]),
        max_cut_w=max(estimates) - loss["iron_w"] * min(loss["cut_edge_rel"]),
        margin_w=min(estimates) - 30000,
        iron_w=loss["iron_w"],
        drag_w=loss["mechanical_w"],
        beyond_iron_fit=loss["beyond_fit"],
        fast_peak_a=fast["peak_a"],
        fast_current_ok=fast["current_ok"],
        sampled_peak_a=sampled["peak_a"],
        dense_peak_a=max(v["peak_a"] for v in audits),
        device_est_a=max(sampled["device_a"], *[v["device_est_a"] for v in audits]),
        max_phase_rms_a=max(*sampled["rms_a"], *[v["max_rms_a"] for v in audits]),
        max_j_a_mm2=max(sampled["max_j_a_mm2"], *[v["max_j_a_mm2"] for v in audits]),
        physical_gate="unknown",
    )
    return row, evidence, audits


def write_records(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    save(path, [{k: r.get(k) for k in keys} for r in rows])


def summarize(rows):
    result = []
    for section in ("H", "F"):
        pair = sorted(
            [
                r
                for r in rows
                if r["id"] == section + "-7.0"
                and r["bus_v"] == 295
                and r["rpm"] == NOMINAL
                and r["n"] == 52
            ],
            key=lambda r: r["rank"],
        )
        require([r["rank"] for r in pair] == [0, 1], "retune quota")
        ref = pair[0]
        close(
            round(ref["field_shaft_w"] / 1000, 3),
            31.002 if section == "H" else 31.459,
            "shift regression",
        )
        best = {
            "section": section,
            "fixed_map_w": ref["fast_shaft_w"],
            "fixed_field_w": ref["field_shaft_w"],
            "quota": 2,
            "pair_valid": all(r["valid"] and r["gate"] != "unresolved" for r in pair),
        }
        if best["pair_valid"]:
            for tag, field in [("fast", "fast_shaft_w"), ("coupled", "field_shaft_w")]:
                pick = max(pair, key=lambda r: r[field])
                best.update(
                    {
                        tag + "_rank": pick["rank"],
                        tag + "_best_w": pick[field],
                        tag + "_gain_w": pick[field] - ref[field],
                    }
                )
        result.append(best)
    h, f = result
    require(
        h["fixed_map_w"] > f["fixed_map_w"] and h["fixed_field_w"] < f["fixed_field_w"],
        "reversal",
    )
    return result


def refine(rows):
    for a in rows:
        if a["n"] != 52:
            continue
        for b in rows:
            if b["n"] != 104 or any(
                a[k] != b[k]
                for k in ("motor_hash", "bus_v", "rpm", "on_deg", "off_deg", "cap_a")
            ):
                continue
            both = a["valid"] and b["valid"]
            yield {
                "id": a["id"],
                "rpm": a["rpm"],
                "bus_v": a["bus_v"],
                "base": a["cache"],
                "fine": b["cache"],
                "both_valid": both,
                "field_delta_w": b["field_shaft_w"] - a["field_shaft_w"]
                if both
                else None,
                "device_delta_a": b["device_est_a"] - a["device_est_a"]
                if both
                else None,
                "lower_w": min(a["min_cut_w"], b["min_cut_w"]) if both else None,
                "upper_w": max(a["max_cut_w"], b["max_cut_w"]) if both else None,
            }


def coverage(rows):
    dev = table(OUT / "pools/diagnostics.csv")
    pools = table(OUT / "pools/audit.csv")
    controls = table(OUT / "audit/families.csv")
    for ns, nr, _ in FAMILIES:
        family = f"{ns}/{nr}"
        part = [r for r in rows if r["family"] == family]
        audit = [r for r in pools if r["family"] == family]
        require(len(audit) == 60, "pool")
        ratings = Counter(r["status"] for r in dev if r["family"] == family)
        yield {
            "family": family,
            "M03A_295": next(
                r["outcome"]
                for r in controls
                if r["bus"] == "295" and r["family"] == family
            ),
            "diagnostic": sum(ratings.values()),
            "geometry_invalid": ratings["invalid geometry"],
            "stage_reject": ratings["stage reject"],
            "mechanical_review": ratings["mechanical review"],
            "frequency_excluded": ratings["unsupported frequency"],
            "pre_map_survivor": ratings["pre-map survivor"],
            "blind": len(audit),
            "calibration": 12,
            "dev_lineages": len({r["lineage"] for r in part}),
            "attempts": len(part),
            "guarded_pairs": sum(r["valid"] for r in part),
            "beyond_iron_fit": sum(r.get("beyond_iron_fit", False) for r in part),
            **{
                f"V{v}_valid": sum(r["bus_v"] == v and r["valid"] for r in part)
                for v in [295, 300, 355]
            },
            **{
                name: sum(r["valid"] and predicate(r) for r in part)
                for name, predicate in [
                    ("low", lambda x: x["rpm"] < 10000),
                    ("nominal", lambda x: x["rpm"] == NOMINAL),
                    ("dog", lambda x: x["rpm"] == DOG),
                    (
                        "other",
                        lambda x: x["rpm"] >= 10000 and x["rpm"] not in (NOMINAL, DOG),
                    ),
                ]
            },
            "support": "development only" if part else "no registered map",
            "population_labels": "none",
        }


def plot(path, rows):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.9))
    fig.subplots_adjust(top=0.75, bottom=0.19, left=0.08, right=0.98, wspace=0.23)
    fig.text(
        0.08,
        0.91,
        "Receiving point    /    295 V    ·    14,851.2 rpm",
        fontsize=16,
        weight="bold",
    )
    fig.text(
        0.08,
        0.845,
        "Adjusted shaft estimates with shared iron and drag debits    ·    ideal current limiter",
        fontsize=11,
    )
    for ax in [a, b]:
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="y", color="#dadada")
        ax.set_axisbelow(True)
        ax.set_ylabel("kW")
        ax.axhline(30, ls=":", lw=1.7, color="#9e4e27")
    a.set_title(
        "A   /   Same controls within each pair", loc="left", fontsize=11, weight="bold"
    )
    b.set_title(
        "B   /   Coupled field at fixed budget", loc="left", fontsize=11, weight="bold"
    )
    for section, color, name in [("H", "#12644e", "H"), ("F", "#99466d", "Field cut")]:
        pairs = sorted(
            [
                r
                for r in rows
                if r["bus_v"] == 295
                and r["id"][0] == section
                and r["rpm"] == NOMINAL
                and r["n"] == 52
            ],
            key=lambda r: r["rank"],
        )
        y = [pairs[0]["fast_shaft_w"] / 1000, pairs[0]["field_shaft_w"] / 1000]
        a.plot([0, 1], y, "o-", lw=2.3, color=color, label=name)
        for i, v in enumerate(y):
            a.annotate(
                f"{v:.3f}",
                (i, v),
                xytext=(-8 if not i else 8, 0),
                textcoords="offset points",
                ha="right" if not i else "left",
                va="center",
                color=color,
            )
        for r in pairs:
            if not r["valid"]:
                continue
            x = r["rank"] + (-0.145 if section == "H" else 0.145)
            v = r["field_shaft_w"] / 1000
            b.bar(x, v, width=0.26, color=color)
            b.text(x, v + 0.07, f"{v:.3f}", ha="center", color=color, fontsize=10)
            b.vlines(x, r["min_cut_w"] / 1000, r["max_cut_w"] / 1000, color="#202020")
    a.set_xticks([0, 1], ["Fast map", "Coupled field"])
    a.set_xlim(-0.45, 1.45)
    a.set_ylim(29.7, 34.5)
    a.legend(frameon=False, loc="upper right")
    b.set_xticks([0, 1], ["Archive", "Alternative"])
    b.set_ylim(29, 32.5)
    fig.text(
        0.08,
        0.046,
        "Dotted line at 30 kW    ·    Bars start at 29 kW    ·    Whiskers show cut and loop sensitivity only",
        fontsize=9,
    )
    fig.savefig(path / "shift.png", dpi=160)
    plt.close(fig)


def run(path):
    seal()
    ledger = read(CACHE / "ledger.json")
    require(next_case(ledger) == len(CASES), "unfinished panel")
    data, base, solver = verify()
    check(data)
    rows = []
    audits = []
    sources = {}

    def replay(folder, case, archive=None, receipt=None):
        row, raw, loops = evaluate(folder, case, data, base, solver, archive)
        row["receipt"] = receipt["label"] if receipt else ""
        row["charged_point_s"] = receipt["seconds"] if receipt else None
        rows.append(row)
        sources[row["cache"]] = raw
        audits.extend(loops)

    for old in table(D / "coupled.csv"):
        case = (old["id"][0], int(old["bus"]), float(old["rpm"]), 0, int(old["count"]))
        replay(source(old), case, archive=old)
    for r in ledger["receipts"]:
        if r["task"] != "pairs" or r["status"] != "complete":
            continue
        point = read(CACHE / r["label"] / "point.json")
        case = tuple(point["case"])
        require(key(data, case) == point["cache"], "registered case")
        replay(check_files(point), case, receipt=r)
    require(len(rows) == len(sources) == 24, "duplicate cache")
    write_records(path / "points.csv", rows)
    save(path / "work.csv", audits)
    write(path / "sources.json", sources)
    write(path / "motors.json", data)
    write_records(path / "retune.csv", summarize(rows))
    save(path / "resolution.csv", refine(rows))
    save(path / "coverage.csv", coverage(rows))
    plot(path, rows)
    grid_check(path)
    print(
        "Panel", len(rows), Counter(r["gate"] for r in rows), read(path / "grid.json")
    )


if __name__ == "__main__":
    run(batch())
