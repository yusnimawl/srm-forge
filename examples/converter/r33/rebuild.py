"""Replay the stopped step algebra and compare the completed coarse ADC record."""

import csv

import numpy as np

from ..r32.plan import chart
from .replay import R, compare, currents
from .run import BASE, HERE, read, require, sha

DEST = BASE / "m01-r33"


def failed_step():
    conf = read(HERE / "plan.json")
    receipt = read(DEST / "receipt.json")
    require(
        sha(HERE / "plan.json") == receipt["plan"]
        and receipt["attempts"] == [200, 100]
        and receipt["stop"] == "support",
        "receipt",
    )
    m = chart()
    diag = read(DEST / "rejected.json")
    t = diag["theta"]
    H = m.H(t)
    u = m.u(t)
    dt = 1e-7
    lhs = H + np.eye(4) * R * dt / 2
    b = m.p(t) - H @ u
    target = (
        np.array(diag["prior_flux"])
        + dt * (np.array(diag["voltage"]) - R * np.array(diag["prior_amps"]) / 2)
        - b
    )
    x, res, active = currents(lhs, target)
    for key, value in [
        ("target", target),
        ("matrix", H),
        ("residual", res),
        ("amps", x),
        ("flux", H @ x + b),
        ("conducting", H[np.ix_(active, active)]),
    ]:
        np.testing.assert_allclose(value, diag[key], rtol=1e-12, atol=1e-13)
    require(
        max(x) < conf["guard_a"]
        and min(diag["pivots"]) > 1e-6
        and np.linalg.norm(x - u) > conf["radius_a"],
        "stop cause",
    )
    return x - u


def audit():
    r = read(DEST / "result-200.json")
    require(
        np.array_equal(compare(r["effective"], r["expected"], 200), r["errors_ns"]),
        "edges",
    )
    for a, b in zip(r["samples"], read(BASE / "m01-r31/gates.json"), strict=True):
        require(a["ns"] == b["ns"], "time")
        for j, p in enumerate("ABCD"):
            yield {
                "time_ns": a["ns"],
                "phase": p,
                "current_a": a["amps"][j],
                "coarse_a": b["amps"][j],
                "delta_adc_a": a["adc"][j] - b["adc"][j],
                "delta_request": a["request"][j] - b["request"][j],
            }


if __name__ == "__main__":
    d = failed_step()
    print(d, np.linalg.norm(d))
    data = list(audit())
    print(
        sum(r["delta_adc_a"] != 0 for r in data),
        sum(r["delta_request"] != 0 for r in data),
    )
    with (DEST / "feedback.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
