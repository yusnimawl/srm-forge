"""Read-only forensic checks. No stepping of the original bridge."""

import csv
import hashlib
from pathlib import Path

import numpy as np

from ..field import local, trace
from ..m01 import DATA, TOP, read, require, save, sha


def write(path, records):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(records)


def spectrum(h, active, dt, R):
    """The last pivots are a reconstruction at stored currents, not at an unlogged iterate."""
    b = h[np.ix_(active, active)]
    a = h + 0.5 * dt * R * np.eye(4)
    a[~active] = np.eye(4)[~active]
    pivots = []
    for j in range(4):
        pivots.append(1e6 * a[j, j] if active[j] else None)
        a[j + 1 :, j + 1 :] -= np.outer(a[j + 1 :, j], a[j, j + 1 :]) / a[j, j]
    return {
        "full_uh": h * 1e6,
        "active_uh": b * 1e6,
        "full_min_uh": np.linalg.eigvalsh(h)[0] * 1e6,
        "active_min_uh": np.linalg.eigvalsh(b)[0] * 1e6,
        "reconstructed_pivots_uh": pivots,
    }


def diagnose(root: Path, out: Path):
    pub = DATA / "m01"
    manifest = read(pub / "manifest.json")
    for name, key in manifest["artifacts"].items():
        require(sha(pub / name) == key, "r1 artifact drift")
    result = read(pub / "result.json")
    rows = np.load(root / "table.npy")
    require(hashlib.sha256(rows.tobytes()).hexdigest() == manifest["map"]["table_sha256"], "table drift")
    di = manifest["map"]["current_step_a"]
    table = rows, di
    r = manifest["winding"]["resistance"]
    zero = np.stack([local(table, k / len(rows), np.zeros(4))[0] for k in range(len(rows))])
    # One-sided derivative on each linear interval. Positive residual drives the off diode.
    deriv = (np.roll(zero, -1, axis=0) - zero) * len(rows) * TOP / 10
    offset = rows[:, -20:-16]
    single = np.stack([np.roll(rows[:, 0], j * len(rows) // 4) for j in range(4)], axis=1)
    require(np.max(abs(single * rows[:, -24:-20] + offset - zero)) < 1e-13, "offset decomposition")
    tab = []
    for k in range(len(rows)):
        record = {"degrees": k * 60 / len(rows)}
        for key, values in [
            ("single_wb", single),
            ("offset_wb", offset),
            ("zero_wb", zero),
            ("speed_v", deriv),
            ("blocked_v", -297 - deriv),
        ]:
            record.update({key + "_" + p: values[k, j] for j, p in enumerate("ABCD")})
        tab.append(record)
    write(out / "zero-r1.csv", tab)
    boundary = 14 * di
    diag = {
        "max_offset_wb": abs(offset).max(0),
        "max_single_wb": abs(single).max(0),
        "max_blocked_v": (-297 - deriv).max(0),
        "min_speed_v": deriv.min(0),
        "B_knot_a": boundary,
    }
    for name in ["pilot", "refine"]:
        require(sha(root / (name + ".bin")) == result["traces"][name]["sha256"], "trace identity")
        x = trace(root, name)
        dt = x[1, 0]
        cmd, gate = [np.flatnonzero(x[:, k : k + 4].any(axis=1))[0] for k in [23, 27]]
        first = np.flatnonzero(x[:cmd, 6] > 0)[0]
        peak = x[:cmd, 6].argmax()
        stop = np.searchsorted(x[:, 0] * 1e6, 1144.1 - 1e-6)
        around = []
        for idx in [stop - 1, stop, len(x) - 1]:
            pitch = x[idx, 0] * TOP / 10
            orig = x[idx, 3:7]
            for shift in [None, -1e-6, 1e-6]:
                i = orig.copy()
                if shift is not None:
                    i[1] = boundary + shift
                p, h, _ = local(table, pitch, i)
                if shift is None:
                    require(np.max(abs(p - x[idx, 7:11])) < 1e-10, "stored flux mismatch")
                around.append(
                    {
                        "us": x[idx, 0] * 1e6,
                        "deg": pitch % 1 * 60,
                        "amps": i,
                        "offset_a": shift,
                        **spectrum(h, i > 0, dt, r),
                    }
                )
        diag[name] = {
            "cmd_us": x[cmd, 0] * 1e6,
            "gate_us": x[gate, 0] * 1e6,
            "first_D_us": x[first, 0] * 1e6,
            "peak_us": x[peak, 0] * 1e6,
            "peak_a": x[:cmd, 3:7].max(0),
            "link_a": -x[peak, 3:7].sum(),
            "returned_j": 295 * dt * ((x[:cmd, 3:7] + x[1 : cmd + 1, 3:7]) / 2).sum(),
            "boundary": around,
        }
    q = result["field"]["probes"][-1]
    diag["neighbor"] = {
        k: spectrum(np.array(q[k]["incremental_uh"]) * 1e-6, np.array(q["amps"]) > 0, 50e-9, r)
        for k in ("local", "fe")
    }
    save(out / "r1-diagnosis.json", diag)
