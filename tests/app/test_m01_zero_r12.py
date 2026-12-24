import numpy as np
import pytest

from examples.converter.r12.patch import STEP, UNITS5, Linear, reduce_zero
from examples.converter.r12.run import PLAN, authorize


def test_angular_energy():
    m = Linear(
        [
            {
                "tick": k,
                "h": 0.001 * np.eye(4) + k * STEP * 0.0001,
                "slope": np.full((4, 4), 0.0001),
            }
            for k in [20, 23, 26]
        ]
    )
    i = np.arange(4.0)
    for k in [21, 23, 25]:
        r = m.state(k, i)
        assert r["nm"] == pytest.approx(0.00005 * i.sum() ** 2)
        assert r["psi"][0] > 0
        assert m.state(k, np.zeros(4))["nm"] == 0
    with pytest.raises(ValueError):
        m.state(19, i)


def test_guard_and_zero_integrity():
    with pytest.raises(ValueError, match="tests prohibited"):
        authorize({}, None)
    q = PLAN["states"][0]
    r = {
        **q,
        "requested": q["amps"],
        "units": UNITS5,
        "order": "ABCD",
        "status": "OK",
        "load": 1,
        "residual": 0,
        "delta": 0,
        "mesh": {"theta": q["theta"], "size": [1248, 94231, 188247, 2496]},
        "nm": 0,
        "vw": 0,
        "energy": 0,
        "coenergy": 0,
        "psi": [0.0] * 4,
        "h": np.eye(4) * 0.001,
    }
    assert reduce_zero(q, r, np.eye(4))["slope"][0, 0] < 0
    for d in (
        {"load": 0.1},
        {"delta": 1},
        {"nm": 0.1},
        {"psi": [0, 0, 0, 1]},
        {"h": np.eye(3)},
    ):
        with pytest.raises(ValueError):
            reduce_zero(q, {**r, **d}, np.eye(4))
