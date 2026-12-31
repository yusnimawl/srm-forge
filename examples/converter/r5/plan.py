"""Freeze identical-current requests, their controls and r3 outputs before unblinding."""

import math
from pathlib import Path

import numpy as np

from ..blind_report import OUT, records
from ..r3.model import Potential
from ..r3.run import encode
from ..r4.checks import BASE, R3, UNITS, digest, read, require, sha
from ..r4.run import PLAN as PRIOR

HERE = Path(__file__).parent
START = "9da05b2a923f2f9c5e94ae0f762b253cb53261ac"
STEP = math.pi / 624
SCALE = {"k": 59 / 40, "s": 1.0, "end_h": 1.6955670672663902e-05}
UNITS5 = {**UNITS, "theta": "rad", "energy": "J", "coenergy": "J", "vw": "N m"}


def distance(i, a, b):
    a = np.array(a)
    d = np.subtract(b, a)
    f = (i - a) @ d / (d @ d)
    return {"fraction": f, "distance_a": np.linalg.norm(i - a - np.clip(f, 0, 1) * d)}


def coverage(i, sl):
    a, b = sl["knots"][-2:]
    lo, hi = np.sort([a["i"], b["i"]], axis=0)
    q = i @ sl["axis"]
    dist = distance(i, a["i"], b["i"])
    return {
        **dist,
        "tick": sl["tick"],
        "phase_min": lo,
        "phase_max": hi,
        "q": q,
        "segment_q": [a["q"], b["q"]],
        "all_knots_q": [0, b["q"]],
        "projected_segment": bool(a["q"] <= q <= b["q"]),
        "mode": "interpolation" if dist["distance_a"] < 1e-10 else "off segment",
    }


def generate():
    require(len(list(records())) == 4, "r4 regressions")
    reg = read(BASE / "m01-r2/registration.json")
    params = read(R3 / "coefficients.json")
    model = Potential(params)
    controls = [
        next(x for x in reg["known"] if x["label"] == "before_stop"),
        read(OUT / "critical.json"),
    ]
    states = []
    for n, c in enumerate(controls, 1):
        i = np.array(c["amps"])
        for t in (c["tick"], 71 - c["tick"], 35.5):
            q = {"label": f"I{n}-{t}", "amps": c["amps"], "tick": t, "theta": t * STEP}
            w, p, h, tau = model.state(q["theta"], i)
            pred = {**q, "joule": w, "psi": p, "h": h, "nm": tau}
            states.append(
                {
                    **q,
                    "prediction": pred,
                    "sha256": digest(pred),
                    "control": c if t == c["tick"] else None,
                    "support": [
                        coverage(i, s) for s in params if s["tick"] in (35, 36)
                    ],
                }
            )
    files = [
        BASE / x
        for x in (
            "m01/manifest.json",
            "m01-r2/registration.json",
            "m01-r3/coefficients.json",
            "m01-r4/manifest.json",
        )
    ]
    return {
        "revision": "M01-r5",
        "parent": START,
        "motor": PRIOR["motor"],
        "case": PRIOR["case"],
        "budget_s": 300,
        "attempts": 6,
        "units": UNITS5,
        "scale": SCALE,
        "states": states,
        "inputs": {str(f.relative_to(BASE)): sha(f) for f in files},
        "evaluator": sha(HERE.parent / "r3/model.py"),
        "control_abs": {"nm": 1e-5, "psi": 1e-8, "h": 1e-9},
        "identity_j": 1e-6,
        "limits": PRIOR["limits"],
        "mesh": [1248, 94231, 188247, 2496],
        "solver": "ngsolve",
        "versions": read(OUT / "status.json")["identity"]["versions"],
        "stop": "Control failure or invalid evidence stops dispatch. R3 discrepancies are diagnostic.",
    }


if __name__ == "__main__":
    with (HERE / "plan.json").open("x") as f:
        f.write(encode(generate()))
