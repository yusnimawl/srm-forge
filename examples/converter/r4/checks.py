"""Saved artifact verification and pure static comparison functions."""

import math
from pathlib import Path

import numpy as np

from ..r3.model import PITCH, Potential
from ..r3.reproduce import BASE, archived, read, require, sha
from ..r3.run import digest, files

HERE = Path(__file__).parent
R3 = BASE / "m01-r3"
HEAD = "126ad75dea196bf245d16f93e5d96000df175f8e"
PRED = "454ee922524e5754a01d918f699a97a06cab56c75f303ecced06f5be343cbf44"
UNITS = {
    "order": "ABCD",
    "amps": "A",
    "psi": "Wb turn",
    "h": "H",
    "nm": "N m",
    "tick": "mechanical pi/624 rad",
}
OMEGA = 18961.8 * math.pi / 30
LIMITS = read(R3 / "freeze.json")["limits"]


def verify_predictions(items, blind, file_hash):
    require(file_hash == PRED and len(items) == len(blind) == 4, "prediction file hash or count")
    for item, q in zip(items, blind, strict=True):
        p = item["prediction"]
        require(item["sha256"] == digest(p), "individual hash")
        require({k: p[k] for k in q} == q, "input order")
        check_arrays(p)
        idx = np.flatnonzero(np.array(q["amps"]) > 0)
        require(np.array_equal(np.array(p["h"])[np.ix_(idx, idx)], p["active_h"]), "active matrix")
    return items


def check_arrays(x):
    for k, shape in (("amps", (4,)), ("h", (4, 4)), ("psi", (4,)), ("nm", ())):
        v = np.asarray(x[k])
        require(v.shape == shape and np.isfinite(v).all(), f"invalid {k}")


def verify():
    require(
        sha(R3 / "manifest.json") == "3d428a7273eebcec7a0bb86b09c56ea7fbc5c30b71ee9b53ae9bc640893bf8b8",
        "manifest",
    )
    m = read(R3 / "manifest.json")
    for folder, kind in ((BASE, "inputs"), (R3, "artifacts")):
        for f, key in m[kind].items():
            require(sha(folder / f) == key, "changed " + f)
    frozen = read(R3 / "freeze.json")
    require(
        files() == frozen["identity"]["code"] and frozen["coefficients"] == sha(R3 / "coefficients.json"),
        "candidate drift",
    )
    r = read(R3 / "result.json")
    require(
        r["verdict"] == "pass" and r["freeze"] == sha(R3 / "freeze.json") and r["prediction_sha256"] == PRED,
        "saved verdict",
    )
    _, reg = archived()
    return verify_predictions(read(R3 / "predictions.json"), reg["blind"], sha(R3 / "predictions.json"))


def angular():
    """Only the three specified angular states, plus centered derivative checks."""
    reg = read(BASE / "m01-r2/registration.json")
    i = np.array(next(q["amps"] for q in reg["known"] if q["label"] == "before_stop"))
    model = Potential(read(R3 / "coefficients.json"))
    step = PITCH / 208
    rows = []
    for tick in (35, 35.5, 36):
        w, p, h, t = model.state(tick * step, i)
        rows.append(
            {
                "tick": tick,
                "joule": w,
                "psi": p,
                "h": h,
                "nm": t,
                "min_uh": np.linalg.eigvalsh(h)[0] * 1e6,
                "abc_uh": np.linalg.eigvalsh(h[:3, :3])[0] * 1e6,
            }
        )
    a, b, c = rows
    mean = (c["joule"] - a["joule"]) / step
    closed = 35 / 16 * mean - 19 / 32 * (a["nm"] + c["nm"])
    x = 35.5 * step
    fd = (model.state(x + 1e-7, i)[0] - model.state(x - 1e-7, i)[0]) / 2e-7
    cols = [
        (model.state(36 * step, i + d)[1] - model.state(36 * step, i - d)[1]) / 2e-4 for d in np.eye(4) * 1e-4
    ]
    jac = np.column_stack(cols)
    require(
        abs(closed - b["nm"]) < 1e-7 and abs(fd - b["nm"]) < 1e-4 and abs(b["nm"] - 288.340) < 0.001,
        "angular torque",
    )
    require(
        abs(jac - c["h"]).max() < 1e-9
        and abs(c["min_uh"] + 60.01) < 0.02
        and abs(c["abc_uh"] + 33.18) < 0.02,
        "inductance",
    )
    return {
        "amps": i,
        "rows": rows,
        "delta_j": c["joule"] - a["joule"],
        "mean_nm": mean,
        "closed_nm": closed,
        "fd_nm": fd,
        "jac_error_h": abs(jac - c["h"]).max(),
        "fd_min_uh": np.linalg.eigvalsh(jac)[0] * 1e6,
        "fd_abc_uh": np.linalg.eigvalsh(jac[:3, :3])[0] * 1e6,
    }


def diagnostics(h, mask):
    s = (h + h.T) / 2
    return {
        "symmetry_h": abs(h - h.T).max(),
        "min_uh": np.linalg.eigvalsh(s)[0] * 1e6,
        "active_uh": np.linalg.eigvalsh(s[np.ix_(mask, mask)])[0] * 1e6,
    }


def compare(item, field):
    p = item["prediction"]
    require(digest(p) == item["sha256"], "prediction identity")
    require(field["units"] == UNITS and field["converged"] is True, "units, order or convergence")
    require(all(p[k] == field[k] for k in ("label", "tick", "amps")), "state mismatch")
    for x in (p, field):
        check_arrays(x)
    mask = np.array(p["amps"]) > 0
    flux = np.subtract(p["psi"], field["psi"])
    dt = p["nm"] - field["nm"]
    model, ref = [diagnostics(np.array(x["h"]), mask) for x in (p, field)]
    dh = np.subtract(p["h"], field["h"])
    vals = {
        "flux_wb_turn": abs(flux).max(),
        "torque_equivalent_w": abs(dt) * OMEGA,
        "min_eigen_uh": min(x[k] for x in (model, ref) for k in ("min_uh", "active_uh")),
        "symmetry_h": max(model["symmetry_h"], ref["symmetry_h"]),
    }
    # Conservative floating point uncertainty, in each reported unit.
    eps = 128 * np.finfo(float).eps
    scale = max(np.linalg.norm(x["h"], ord=2) for x in (p, field))
    tol = {
        "flux_wb_turn": eps * sum(np.max(abs(np.array(x["psi"]))) for x in (p, field)),
        "torque_equivalent_w": eps * OMEGA * (abs(p["nm"]) + abs(field["nm"])),
        "min_eigen_uh": eps * scale * 1e6,
        "symmetry_h": eps * scale,
    }
    margins = {k: (v - LIMITS[k] if k == "min_eigen_uh" else LIMITS[k] - v) for k, v in vals.items()}
    require(np.isfinite(list(margins.values())).all(), "nonfinite comparison")
    miss = [k for k, m in margins.items() if m < -tol[k]]
    unclear = [k for k, m in margins.items() if abs(m) <= tol[k]]
    return {
        "label": p["label"],
        "prediction_sha256": item["sha256"],
        "raw": field,
        "model": model,
        "fe": ref,
        "active": "".join(np.array(list("ABCD"))[mask]),
        "delta_psi": flux,
        "delta_nm": dt,
        "delta_h": dh,
        "max_delta_uh": abs(dh).max() * 1e6,
        "checks": vals,
        "roundoff": tol,
        "miss": miss,
        "ambiguous": unclear,
        "verdict": "miss" if miss else "unresolved" if unclear else "pass",
    }
