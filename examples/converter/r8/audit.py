"""Test local potential derivatives at omitted angles. No field dispatch."""

import csv
import json
import os
from pathlib import Path

import numpy as np
from scipy.interpolate import make_interp_spline

from ..r4.checks import BASE, OMEGA, UNITS, compare, digest, read, require, sha
from ..r5.plan import STEP

PLAN = read(Path(__file__).with_name("plan.json"))
DEST = BASE / "m01-r8"


def reference(folder):
    m = read(BASE / "m01/manifest.json")
    for k, v in m["baseline_files"].items():
        require(sha(folder / k) == v, "archive drift " + k)
    r = read(folder / "result.json")
    require(
        r["valid"]
        and r["control"] == m["control"]
        and r["cache"] == m["config"]["archive"],
        "case",
    )
    with np.load(folder / "field.npz") as data:
        field = data["torque"].mean() * OMEGA
        for k, j in (
            ("psi", "psi"),
            ("l_inc", "h"),
            ("currents", "amps"),
            ("torque", "nm"),
        ):
            require(
                np.array_equal(
                    data[k],
                    [x[j] for x in read(BASE / "m01-r2/registration.json")["loaded"]],
                ),
                "archive " + k,
            )
    iron = sum(r["regions_w"].values())
    debit = iron * (1 + max(r["cut_edge_rel"])) + r["mechanical_w"]
    adjusted = [field - debit]
    actual = []
    with np.load(folder / "dense.npz") as a:
        for n in [360, 720]:
            i = a[f"amps_{n}"]
            psi = a[f"psi_{n}"]
            mid = (i + np.roll(i, -1, axis=0)) * 0.5
            for end, out in [(psi[0], adjusted), (a[f"end_psi_{n}"], actual)]:
                out.append(
                    np.sum(mid * np.diff(np.vstack([psi, end]), axis=0)) * r["rpm"] / 10
                    - debit
                )
    require(
        abs(adjusted[0] - 34858.21) < 0.01 and np.ptp([*adjusted, *actual]) <= 50,
        "baseline",
    )
    return {
        "adjusted_field_and_closed_loops_w": adjusted,
        "terminal_loops_w": actual,
        "debit_w": debit,
        "spread_w": np.ptp([*adjusted, *actual]),
        "cache": r["cache"],
    }


def curve(data, degree):
    positions = np.array([r["tick"] for r in data])

    def build(k):
        values = np.array([r[k] for r in data])
        return make_interp_spline(
            np.r_[positions, positions[0] + 208] * STEP,
            np.concatenate([values, values[:1]]),
            k=degree,
            bc_type="periodic",
        )

    return [build(k) for k in ["amps", "psi", "nm", "h"]]


def evaluate(splines, angle, i):
    # W'(angle,i) = F(angle) + p·d + d^T H d / 2, d = i - u(angle).
    # F' = T + p·u'. Its pitch integral must vanish for a periodic potential.
    u, p, t, h = splines
    d = i - u(angle)
    a = h(angle)
    a = (a + a.T) / 2
    tau = t(angle) + (p(angle, 1) - a @ u(angle, 1)) @ d + 0.5 * d @ h(angle, 1) @ d
    return p(angle) + a @ d, a, tau, np.linalg.norm(d)


def closure(data, splines):
    u, p, t, _ = splines
    z, w = np.polynomial.legendre.leggauss(6)
    x = np.array([r["tick"] for r in data]) * STEP
    span = np.diff(np.r_[x, x[0] + 208 * STEP])[:, None]
    a = x[:, None] + span * (1 + z) / 2
    return float(
        np.sum((t(a) + (p(a) * u(a, 1)).sum(axis=-1)) * w * span / 2) * 1896.18
    )


def assess(splines, r, degree, source):
    p, h, t, dist = evaluate(splines, r["tick"] * STEP, np.array(r["amps"]))
    q = {"label": r.get("label", str(r["tick"])), "tick": r["tick"], "amps": r["amps"]}
    pred = {**q, "psi": p, "h": h, "nm": float(t)}
    c = compare(
        {"prediction": pred, "sha256": digest(pred)},
        {**r, **q, "units": UNITS, "converged": True},
    )
    return {
        "source": source,
        "degree": degree,
        "label": q["label"],
        "tick": r["tick"],
        "distance_a": dist,
        "max_mwb": c["checks"]["flux_wb_turn"] * 1000,
        "signed_w": OMEGA * c["delta_nm"],
        "min_uh": c["checks"]["min_eigen_uh"],
        "verdict": c["verdict"],
    }


def check():
    for k, v in PLAN["inputs"].items():
        require(sha(BASE / k) == v, k)
    reg = read(BASE / "m01-r2/registration.json")
    data = reg["loaded"]
    probes = reg["known"] + [
        read(BASE / "m01-r4" / (q["label"] + ".json")) for q in reg["blind"]
    ]
    rows = []
    result = {}
    for degree in (3, 5):
        for j, r in enumerate(data):
            rows.append(
                assess(curve(data[:j] + data[j + 1 :], degree), r, degree, "omitted")
            )
        fit = curve(data, degree)
        result[str(degree)] = closure(data, fit)
        rows.extend(assess(fit, r, degree, "probe") for r in probes)
    return rows, result


def main():
    rows, power = check()
    DEST.mkdir(exist_ok=True)
    with (DEST / "coverage.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print("closed-path residual W", power)
    for k in ("omitted", "probe"):
        for d in (3, 5):
            xs = [r for r in rows if r["source"] == k and r["degree"] == d]
            print(
                k,
                d,
                sum(r["verdict"] == "pass" for r in xs),
                len(xs),
                max(r["max_mwb"] for r in xs),
                max(abs(r["signed_w"]) for r in xs),
                min(r["distance_a"] for r in xs),
                max(r["distance_a"] for r in xs),
            )
    if "OUT" in os.environ:
        (folder,) = Path(os.environ["OUT"]).glob("coupled/H-7.0-295-18961.8-*/")
        a = reference(folder)
        print(a)
        (DEST / "reference.json").write_text(
            json.dumps({"closure_w": power, **a}, indent=2) + "\n"
        )


if __name__ == "__main__":
    main()
