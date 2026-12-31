"""M01-r4 guards and numerical decisions. No FE execution or blind answers."""

import copy

import numpy as np
import pytest

from examples.converter.r4.checks import (
    PRED,
    UNITS,
    angular,
    compare,
    digest,
    read,
    verify,
    verify_predictions,
)
from examples.converter.r4.run import PLAN, authorized, serial, worker


def fake(q):
    return {**q, "units": UNITS, "converged": True, "psi": [0.0] * 4, "nm": 0.0, "h": np.eye(4) * 0.001}


def unit_pair():
    f = fake(PLAN["states"][1])
    p = copy.deepcopy(f)
    return {"prediction": p, "sha256": digest(p)}, f


def test_frozen_order_and_hash():
    items = verify()
    with pytest.raises(ValueError, match="order"):
        verify_predictions(items, PLAN["states"][::-1], PRED)
    with pytest.raises(ValueError, match="file hash"):
        verify_predictions(items, PLAN["states"], "bad")
    items[0]["prediction"]["tick"] = 43
    with pytest.raises(ValueError, match="individual"):
        verify_predictions(items, PLAN["states"], PRED)


def test_angular_extension_is_blocked():
    a = angular()
    assert a["closed_nm"] == pytest.approx(288.339926, abs=1e-5)
    assert a["fd_min_uh"] < 0 and a["fd_abc_uh"] < 0


def test_unauthorized_and_test_worker_blocked(tmp_path):
    with pytest.raises(ValueError, match="tests cannot"):
        authorized({}, {})
    hold = tmp_path / "hold"
    hold.write_text("{}")
    with pytest.raises(ValueError, match="tests cannot"):
        worker(None, hold, {})
    # Exercise the independent identity gate without removing the test lock.
    from examples.converter.r4.run import valid_token

    assert not valid_token({}, {"commit": "wrong"})


def test_units_shape_finite_order_convergence():
    item, f = unit_pair()
    for changed in (
        {"units": {**UNITS, "psi": "mWb"}},
        {"units": {**UNITS, "order": "ABDC"}},
        {"converged": False},
        {"psi": [np.nan] * 4},
        {"h": np.eye(3)},
        {"nm": np.inf},
        {"tick": 36},
    ):
        with pytest.raises(ValueError):
            compare(item, {**f, **changed})
    with pytest.raises(KeyError):
        compare(item, {})


def test_limits_and_quarter_amp_active():
    item, f = unit_pair()
    assert compare(item, f)["verdict"] == "pass"
    assert compare(item, f)["active"] == "ABCD"
    assert compare(item, {**f, "nm": 0.13})["verdict"] == "miss"
    assert compare(item, {**f, "psi": [0.001, 0, 0, 0]})["verdict"] == "unresolved"
    f["h"][3, 3] = -1e-6
    assert compare(item, f)["verdict"] == "miss"
    f["h"][3, 3] = 0.001
    f["h"][2, 1] = 0.00001
    assert compare(item, f)["miss"] == ["symmetry_h"]


@pytest.mark.parametrize("failure", ["miss", "missing", "timeout", "interrupt", "ambiguous", "pass"])
def test_serial_admission(tmp_path, failure):
    items = verify()
    dispatched = []
    now = [0.0]

    def request(q, guard):
        log = read(tmp_path / "ledger.json")
        assert log[-1]["verdict"] == "reserved"
        assert all(r["verdict"] == "pass" for r in log[:-1])
        j = len(dispatched)
        dispatched.append(q)
        p = items[j]["prediction"]
        # Synthetic exact agreement except at the second call.
        f = {**fake(q), "h": p["h"], "psi": p["psi"], "nm": p["nm"]}
        if j == 1:
            if failure == "timeout":
                now[0] = 300
                guard()
            if failure == "missing":
                return None
            if failure == "interrupt":
                raise KeyboardInterrupt
            if failure in ("miss", "ambiguous"):
                f["psi"] = np.array(f["psi"]) + (0.002 if failure == "miss" else 0.001)
        return f

    def go():
        return serial(tmp_path, items, request, lambda: None, lambda: now[0])

    if failure in ("timeout", "missing", "interrupt"):
        with pytest.raises((ValueError, KeyboardInterrupt)):
            go()
    else:
        go()
    ledger = read(tmp_path / "ledger.json")
    assert len(dispatched) == (4 if failure == "pass" else 2)
    assert ledger[-1]["verdict"] == (failure if failure in ("miss", "pass") else "unresolved")
    with pytest.raises(ValueError, match="no restart"):
        go()
