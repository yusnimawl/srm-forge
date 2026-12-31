"""Only synthetic field responses. No solver import or startup."""

import copy

import numpy as np
import pytest

from examples.converter.r5.field import scale, score
from examples.converter.r5.plan import STEP, UNITS5, digest
from examples.converter.r5.run import PLAN, authorize, read, serial


def fake(q):
    i = np.array(q["amps"]) * 1.475
    h = np.eye(4) * 0.001
    e = i @ h @ i / 2
    return {
        "mesh": {
            "theta": q["theta"],
            "size": PLAN["mesh"],
            "band_min_deg": 20,
            "band_min_m2": 1e-9,
        },
        "label": q["label"],
        "tick": q["tick"],
        "units": UNITS5,
        "order": "ABCD",
        "theta": q["theta"],
        "requested": q["amps"],
        "amps": i,
        "h": h,
        "psi": h @ i,
        "energy": e,
        "coenergy": e,
        "nm": 1.0,
        "vw": 1.0,
        "load": 1,
        "status": "OK",
        "residual": 1e-9,
        "delta": 1e-9,
    }


def test_units_and_controls():
    q = PLAN["states"][0]
    f = fake(q)
    i = np.array(q["amps"])
    s = scale(f, i, 2, 3, 5e-5)
    np.testing.assert_allclose(s["psi"], 6 * f["psi"] + 0.0002 * i)
    np.testing.assert_allclose(s["h"], np.eye(4) * 0.0122)
    assert s["nm"] == s["vw"] == 3 and s["energy"] == pytest.approx(
        3 * f["energy"] + 0.0001 * (i @ i)
    )
    with pytest.raises(ValueError, match="control"):
        score(PLAN, q, f, f["mesh"])
    with pytest.raises(ValueError, match="tests"):
        authorize({}, None)
    for t in PLAN["states"]:
        assert t["theta"] == t["tick"] * STEP and digest(t["prediction"]) == t["sha256"]


@pytest.mark.parametrize(
    "bad",
    [
        {"order": "ABDC"},
        {"units": {}},
        {"load": 0.8},
        {"status": "NONCONVERGED"},
        {"energy": 0},
        {"theta": 36 * STEP},
        {"residual": np.nan},
        {"h": None},
        {"amps": [1, 2, 3, 4]},
    ],
)
def test_bad_field(bad):
    q = PLAN["states"][2]
    f = fake(q)
    with pytest.raises(ValueError):
        score(PLAN, q, {**f, **bad}, f["mesh"])


@pytest.mark.parametrize(
    "mode", ["complete", "cancel", "timeout", "bad_hash", "bad_control", "error"]
)
def test_batch(tmp_path, mode):
    p = copy.deepcopy(PLAN)
    for q in p["states"]:
        if mode != "bad_control":
            q["control"] = None
    if mode == "bad_hash":
        p["states"][-1]["prediction"]["nm"] = 0
    now = [0.0]
    sent = []

    def prepare(guard):
        return {x["label"]: fake(x)["mesh"] for x in p["states"]}

    def request(q, guard):
        log = read(tmp_path / "ledger.json")
        assert log[-1]["status"] == "reserved" and all(
            r["status"] == "saved" for r in log[:-1]
        )
        sent.append(q)
        if mode == "cancel":
            raise KeyboardInterrupt
        if mode == "error":
            raise RuntimeError
        if mode == "timeout":
            now[0] = 300
        guard()
        return fake(q)

    def go():
        serial(tmp_path, p, lambda: None, prepare, request, lambda: now[0])

    if mode == "complete":
        go()
    else:
        with pytest.raises((KeyboardInterrupt, RuntimeError, ValueError)):
            go()
    assert len(sent) == {"complete": 6, "bad_hash": 0}.get(mode, 1)
    with pytest.raises(ValueError, match="prior"):
        go()
