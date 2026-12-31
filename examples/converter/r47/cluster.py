"""Cross-check the r45/r46 cluster against published M01 fields and effective gates."""

import csv

import numpy as np

from ..r31.rebuild import rows as r31_fields
from ..r37.rebuild import rows as r37_fields
from ..r44.plan import BASE, read, require, sha
from ..r44.rebuild import rows as r44_fields
from ..r45.transfer import PITCH, blend, closest, predict, segment, split

DEST = BASE / "m01-r47"
START = 2018000
STOP = 2082733
PHASES = "ABCD"
OMEGA = 18961.8 * np.pi / 30


def table(path):
    path = BASE / path
    manifest = read(path.parent / "manifest.json")
    require(sha(path) == manifest["artifacts"][path.name], "saved artifact hash")
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def stamp(us):
    return round(1000 * float(us))


def failure(status, linkage, power):
    if status not in {"within", "miss"}:
        require(linkage is None and power is None, "guard has a scored error")
        return "guard"
    require(linkage is not None and power is not None, "scored errors missing")
    if linkage > 1 and power > 250:
        result = "both"
    elif linkage > 1:
        result = "linkage"
    elif power > 250:
        result = "torque"
    else:
        result = "none"
    require((result == "none") == (status == "within"), "saved limit classification")
    return result


def phase_values(name, values):
    return dict(zip((f"{name}_{phase}" for phase in PHASES), values, strict=True))


def gate_string(gate):
    return "".join(map(str, gate["gates"]))


def state_row(field, sample, last_gate, next_gate, centers, train, placement):
    t = field["end"]
    theta = field["theta"]
    i = np.array(field["amps"])
    p = field["physical"]
    flux = np.array(p["psi"])
    h = np.array(p["h"])
    np.testing.assert_allclose(theta, t * 1e-9 * OMEGA, rtol=0, atol=2e-15)
    np.testing.assert_array_equal(i, [float(placement[phase]) for phase in PHASES])
    require(
        last_gate["start"] <= field["start"] < t <= last_gate["end"]
        and last_gate["gates"] == field["gates"]
        and last_gate["duty"] == field["duty"]
        and last_gate["v"] == field["v"]
        and placement["gates"] == gate_string(last_gate),
        "effective gates",
    )
    if sample["ns"] == t:
        np.testing.assert_array_equal(i, sample["amps"])
    angle_gap = np.abs((train[:, 0] - theta + PITCH / 2) % PITCH - PITCH / 2)
    distances = np.linalg.norm(train[:, 1:] - i, axis=1)
    same_angle = np.argmin(angle_gap)
    hit = closest(centers, i)
    projection = None
    pair = ""
    if hit:
        _, a, b = hit
        u, v = centers[a][0], centers[b][0]
        d = v - u
        projection = (i - u) @ d / (d @ d)
        pair = f"{a + 1}-{b + 1}"
    return {
        "time_us": t / 1000,
        "step_ns": t - field["start"],
        "theta_rad": theta,
        "theta_mod_pitch_rad": theta % PITCH,
        "sample_age_us": (t - sample["ns"]) / 1000,
        "incoming_gates": gate_string(last_gate),
        "outgoing_gates": gate_string(next_gate),
        **phase_values("current_A", i),
        **phase_values("incoming_voltage_V", field["v"]),
        **phase_values("incoming_duty", last_gate["duty"]),
        **phase_values("outgoing_duty", next_gate["duty"]),
        **phase_values("last_sample_adc_A", sample["adc"]),
        **phase_values("last_sample_request", sample["request"]),
        **phase_values("flux_mWb", flux * 1e3),
        "arkkio_Nm": p["nm"],
        "virtual_Nm": p["vw"],
        "torque_comparator_gap_W": abs(p["nm"] - p["vw"]) * OMEGA,
        "min_uH": np.linalg.eigvalsh(h).min() * 1e6,
        "symmetry_residual_uH": np.max(abs(h - h.T)) * 1e6,
        "flux_consistency_residual_mWb": np.max(abs(field["psi"] - flux)) * 1e3,
        "legendre_residual_J": abs(p["energy"] + p["coenergy"] - i @ flux),
        "field_residual": field["field_residual"],
        "r45_nearest_center_A": min(np.linalg.norm(i - center[0]) for center in centers),
        "r45_pair": pair,
        "r45_projection": projection,
        "r45_transverse_A": None if hit is None else hit[0],
        "r46_nearest_angle_rad": angle_gap[same_angle],
        "r46_current_gap_at_nearest_angle_A": distances[same_angle],
        "r46_min_current_gap_A_any_angle": distances.min(),
    }


def comparisons(field, centers, jets, transfer, kernels):
    t = field["end"]
    i = np.array(field["amps"])
    psi = np.array(field["psi"])
    rows = []
    for method in (segment, blend):
        for stored in (False, True):
            kind = "stored" if stored else "coenergy"
            key = f"{method.__name__}3_{'stored' if stored else 'co'}"
            status = transfer[key]
            power = float(transfer[key + "_W"]) if transfer[key + "_W"] else None
            linkage = float(transfer[key + "_mWb"]) if transfer[key + "_mWb"] else None
            row = {
                "time_us": t / 1000,
                "model": f"r45 {method.__name__}",
                "potential": kind,
                "angular_width_rad": None,
                "status": status,
                "limit_failure": failure(status, linkage, power),
                "max_linkage_error_mWb": linkage,
                "torque_error_W": power,
            }
            if linkage is not None:
                ix = range(3) if method == blend else closest(centers, i)[1:]
                pred, torque = predict(
                    tuple(centers[j] for j in ix),
                    tuple(jets[j] for j in ix),
                    i,
                    stored,
                    method,
                )
                error = (pred - psi) * 1000
                signed_power = (torque - field["physical"]["nm"]) * OMEGA
                np.testing.assert_allclose(
                    [np.max(np.abs(error)), abs(signed_power)],
                    [linkage, power],
                    rtol=1e-8,
                    atol=1e-8,
                )
                row.update(
                    **phase_values("signed_linkage_error_mWb", error),
                    worst_phase=PHASES[np.argmax(abs(error))],
                    signed_torque_error_W=signed_power,
                )
            rows.append(row)
    for model, saved in kernels:
        power = float(saved["W"]) if saved["W"] else None
        linkage = float(saved["mWb"]) if saved["mWb"] else None
        rows.append(
            {
                "time_us": t / 1000,
                "model": model,
                "potential": saved["potential"],
                "angular_width_rad": saved["angular_scale_rad"],
                "status": saved["status"],
                "limit_failure": failure(saved["status"], linkage, power),
                "max_linkage_error_mWb": linkage,
                "torque_error_W": power,
                "model_min_uH": saved["min_uH"],
            }
        )
    return rows


def analyze():
    states = list(split())
    require(len(states) == 73, "r45 holdout changed")
    cutoff = states[0][0]["end"]
    training = [
        (r["end"], r["theta"], *r["amps"])
        for saved in (r31_fields, r37_fields, r44_fields)
        for r, _ in saved()
        if r["end"] < cutoff
    ]
    require(
        len(training) == 225 and max(r[0] for r in training) == 1897950,
        "r46 training split",
    )
    train = np.array(training)[:, 1:]
    samples = read(BASE / "m01-r44/gates.json")
    gates = [g for s in samples for g in s["gates"]]
    placements = {stamp(r["time_us"]): r for r in table("m01-r44/placement.csv")}
    transfers = {stamp(r["us"]): r for r in table("m01-r45/transfer.csv")}
    kernels = [
        (model, r)
        for model, filename in (
            ("r46 initial", "fields.csv"),
            ("r46 regularized", "smooth-fields.csv"),
        )
        for r in table(f"m01-r46/{filename}")
    ]
    field_rows, comparison_rows = [], []
    for field, centers, jets in states:
        t = field["end"]
        if not START <= t <= STOP:
            continue
        sample = next(s for s in reversed(samples) if s["ns"] <= t)
        last_gate = next(g for g in gates if g["start"] < t <= g["end"])
        next_gate = next(g for g in gates if g["start"] <= t < g["end"])
        row = state_row(field, sample, last_gate, next_gate, centers, train, placements[t])
        transfer = transfers[t]
        np.testing.assert_allclose(row["r45_nearest_center_A"], float(transfer["near3_A"]))
        require(row["r45_pair"] == transfer["pair3"], "saved r45 pair")
        if transfer["pair3"]:
            np.testing.assert_allclose(row["r45_transverse_A"], float(transfer["line3_A"]))
        kernel_rows = [(model, r) for model, r in kernels if stamp(r["time_us"]) == t]
        require(len(kernel_rows) == 8, "r46 comparison coverage")
        field_rows.append(row)
        comparison_rows.extend(comparisons(field, centers, jets, transfer, kernel_rows))
    require(len(field_rows) == 12, "r47 cluster coverage")
    return field_rows, comparison_rows


def write(filename, rows):
    with (DEST / filename).open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(key for row in rows for key in row)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def main():
    fields, scores = analyze()
    write("cluster-fields.csv", fields)
    write("cluster-comparisons.csv", scores)


if __name__ == "__main__":
    main()
