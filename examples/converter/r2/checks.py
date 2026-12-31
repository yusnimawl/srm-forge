"""Static checks only. Kinematic conversion of a pointwise torque error is not shaft power."""

import numpy as np

from .model import OMEGA, Chart, off_pitch, verdict


def predict(chart, i):
    i = np.array(i, dtype=float)
    _, psi, h, tau = chart.state(i)
    eps = 1e-4
    grad = np.array([(chart.base(i + d)[0] - chart.base(i - d)[0]) / (2 * eps) for d in eps * np.eye(4)])
    jac = np.column_stack(
        [(chart.base(i + d)[1] - chart.base(i - d)[1]) / (2 * eps) for d in eps * np.eye(4)]
    )
    da = 1e-6
    derivative = (chart.state(i, da)[0] - chart.state(i, -da)[0]) / (2 * da)
    return {
        "amps": i,
        "psi": psi,
        "h": h,
        "nm": tau,
        "gradient_wb_turn": np.max(abs(grad - psi)),
        "derivative_nm": abs(derivative - tau),
        "jacobian_error_h": np.max(abs(jac - h)),
    }


def assess(label, prediction, field, limits):
    h = np.asarray(prediction["h"])
    fe = np.asarray(field["h"])
    delta = np.asarray(prediction["psi"]) - field["psi"]
    dt = prediction["nm"] - field["nm"]
    mask = np.asarray(prediction["amps"]) > 0
    errors = {
        "flux_wb_turn": np.max(abs(delta)),
        "torque_equivalent_w": abs(dt) * OMEGA,
        "min_eigen_uh": min(np.linalg.eigvalsh(h)[0], np.linalg.eigvalsh(fe)[0]) * 1e6,
        "symmetry_h": max(abs(h - h.T).max(), abs(fe - fe.T).max()),
        **{k: prediction[k] for k in ("gradient_wb_turn", "derivative_nm", "jacobian_error_h")},
    }
    return {
        "label": label,
        "prediction": prediction,
        "field": field,
        "delta_wb": delta,
        "delta_nm": dt,
        "model_min_uh": np.linalg.eigvalsh(h)[0] * 1e6,
        "fe_min_uh": np.linalg.eigvalsh(fe)[0] * 1e6,
        "model_active_min_uh": np.linalg.eigvalsh(h[np.ix_(mask, mask)])[0] * 1e6,
        "fe_active_min_uh": np.linalg.eigvalsh(fe[np.ix_(mask, mask)])[0] * 1e6,
        "checks": errors,
        "verdict": verdict(errors, {k: limits[k] for k in errors}),
    }


def loaded(anchors, limits, r):
    charts = [Chart.fit(a) for a in anchors]
    off = []
    for dt in [100e-9, 50e-9]:
        data = off_pitch(charts, dt, r)
        data["verdict"] = verdict(data, {k: limits[k] for k in data if k in limits})
        off.append(data)
    fitted = [
        assess(f"loaded-{j}", predict(c, a["amps"]), a, limits)
        for j, (c, a) in enumerate(zip(charts, anchors, strict=True))
    ]
    return off, fitted


def regressions(result):
    return [
        {
            "label": p["label"],
            "amps": p["amps"],
            "tick": round(p["deg"] * 208 / 60),
            "psi": p["fe"]["wb_turn"],
            "nm": p["fe"]["nm"],
            "h": np.array(p["fe"]["incremental_uh"]) * 1e-6,
        }
        for p in result["field"]["probes"]
    ]


def freeze(calibration, queries):
    """Each derivative uses one chart. Never differentiate the nearest-center selection."""
    frozen = {}
    for q in queries:
        a, b = [c for c in calibration if c["tick"] == q["tick"]]
        i = np.asarray(q["amps"])
        if np.linalg.norm(b["amps"] - i) < np.linalg.norm(a["amps"] - i):
            a, b = b, a
        chart = Chart.fit(a, b)
        frozen[q["label"]] = {"center": a["label"], "tick": q["tick"], **predict(chart, i)}
    return frozen
