"""Propose nearby controls from a settled stroke. Predictions cannot qualify a power point."""

import math
from itertools import product

import numpy as np
from scipy.optimize import brentq

from .block_a import REQUEST_W
from .gate_check import TOL_W, dense


def common_step(open_slot, field_cut):
    """Round the weaker lower estimate down, keeping the next step for a bracket check."""
    rows = (open_slot, field_cut)
    if any(r["gate"] == "unresolved" for r in rows):
        raise ValueError("unresolved power point")
    watts = min(min(r["shaft_w"]) for r in rows)
    return min(REQUEST_W, math.floor(watts / 250) * 250)


def rebase(raw, cap):
    """Move the local flux model to the lower cap, retaining all cross-phase derivatives."""
    currents = np.minimum(raw["currents"], cap)
    delta = np.einsum("nij,nj->ni", raw["l_inc"], currents - raw["currents"])
    return {**raw, "currents": currents, "psi": raw["psi"] + delta}


def propose(model, raw, row, target):
    """Search a 5 by 5 timing neighbourhood at the common 1/6° resolution.

    Predict *changes* in work using the frozen incremental inductances. Keep the
    field-to-loop offset and iron budget fixed here only. Re-solve the selected
    pulse including iron before making any comparison.
    """
    if not row["valid"] or row["spread_w"] > TOL_W or not 0 < target <= min(row["shaft_w"]):
        raise ValueError("no supported target")
    base = row["control"]
    top = base["cap_a"]
    low = 0.97 * top
    # Aim midway between the weakest estimate reaching target and the field reaching +50 W.
    wanted = target + (TOL_W - row["shaft_w"][0] - min(row["shaft_w"])) / 2
    trials = []
    for i, j in product(range(-2, 3), repeat=2):
        controls = {"on_deg": base["on_deg"] + i / 6, "off_deg": base["off_deg"] + j / 6, "target_w": target}

        def predict(cap, controls=controls):
            point, _ = dense(model, rebase(raw, cap), {**controls, "cap_a": cap}, 360)
            if not point["valid"]:
                raise ValueError("unusable prediction")
            return point["loop_w"] - row["steps_360"]["loop_w"], point["dc_w"]

        try:
            if predict(top)[0] < wanted:
                continue
            cap = brentq(lambda a: predict(a)[0] - wanted, low, top, xtol=0.001)
            change, dc = predict(cap)
        except ValueError:
            continue
        trials.append(
            {
                "control": {**controls, "cap_a": cap},
                "predicted_dc_w": dc,
                "predicted_shaft_w": row["shaft_w"][0] + change,
            }
        )
    if not trials:
        raise ValueError("no local prediction within the timing and current bounds")
    return sorted(trials, key=lambda t: t["predicted_dc_w"])
