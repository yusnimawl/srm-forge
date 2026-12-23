"""Static magnetic evidence only. No converter worker, FE or private storage."""

import json
from pathlib import Path

import numpy as np
import pytest

from examples.converter.r2.checks import assess, freeze, predict
from examples.converter.r2.diagnose import spectrum
from examples.converter.r2.model import PITCH, Chart, off_pitch, ring, verdict
from examples.converter.r2.run import (
    LIMITS,
    PLAN,
    check_hold,
    digest,
    eligible,
    pin,
    registered,
)

DATA = Path("docs/validation/drive-lab/feasibility/m01-r2")


def read(name):
    return json.loads((DATA / name).read_text())


def test_no_phantom_field_over_full_pitch():
    charts = [Chart.fit(a) for a in read("registration.json")["loaded"]]
    for c in charts:
        energy, flux, h, torque = c.state(np.zeros(4))
        assert energy == torque == 0 and not flux.any()
        assert np.linalg.eigvalsh(h)[0] > 1e-6
    result = off_pitch(charts, 500e-9, 0.08641)
    assert all(result[k] == 0 for k in LIMITS if k.startswith("off_"))
    i = np.array([11.0, 0.0, 32.0, 15.0])
    theta = 0.232
    w, p, h, t = ring(charts, theta, i)
    assert p[1] != 0
    assert np.allclose(h, h.T)
    eps = 1e-7
    assert (ring(charts, theta + eps, i)[0] - ring(charts, theta - eps, i)[0]) / (2 * eps) == pytest.approx(
        t, abs=1e-6
    )
    assert ring(charts, theta + PITCH, i)[0] == pytest.approx(w)


def test_one_open_phase_preserves_induction_and_signed_reciprocity():
    data = read("registration.json")
    charts = [Chart.fit(a) for a in data["loaded"]]
    for row in read("result.json")["calibration"]:
        if row["label"].startswith("turn_on"):
            continue
        i = np.array(row["amps"])
        mask = i == 0
        assert mask.sum() == 1
        c = Chart.fit(row)
        w, p, h, t = c.state(i)
        assert abs(p[mask][0]) > 1e-4
        assert np.allclose(p, row["psi"])
        assert np.allclose(h, row["h"])
        assert np.linalg.eigvalsh(h)[0] > 1e-6
        assert w > 0 and np.isclose(t, row["nm"])
        assert np.allclose(c.state(-i)[1], -p)
    assert any(np.min(c.tangent) < 0 for c in charts)


def test_analytic_derivatives_away_from_calibration():
    a, b = read("result.json")["calibration"][2:4]
    c = Chart.fit(a, b)
    i = 0.95 * np.array(a["amps"])
    theta = 3e-4
    _, p, h, t = c.state(i, theta)
    eps = 1e-5
    for d, pk, hk in zip(np.eye(4) * eps, p, h, strict=True):
        up = c.state(i + d, theta)
        down = c.state(i - d, theta)
        assert (up[0] - down[0]) / (2 * eps) == pytest.approx(pk, abs=1e-8)
        assert np.allclose((up[1] - down[1]) / (2 * eps), hk, atol=1e-9)
    assert (c.state(i, theta + eps)[0] - c.state(i, theta - eps)[0]) / (2 * eps) == pytest.approx(t, abs=1e-5)


def test_reject_invalid_physics_and_unknown_evidence():
    a = read("registration.json")["loaded"][0]
    with pytest.raises(ValueError):
        Chart.fit({**a, "h": -np.eye(4)})
    with pytest.raises(ValueError):
        Chart.fit({**a, "psi": np.zeros(4)})
    limits = {"min_eigen_uh": 1, "flux_wb_turn": 0.001}
    assert verdict({"min_eigen_uh": 1}, limits) == "miss"
    assert verdict({"min_eigen_uh": 10}, limits) == "unresolved"
    assert verdict({"min_eigen_uh": 10, "flux_wb_turn": np.nan}, limits) == "unresolved"
    assert verdict({"min_eigen_uh": 10, "flux_wb_turn": 0.001}, limits) == "pass"
    p = predict(Chart.fit(a), a["amps"])
    assert assess("bad torque", {**p, "nm": a["nm"] + 0.13}, a, LIMITS)["verdict"] == "miss"
    assert assess("bad flux", {**p, "psi": p["psi"] + 0.0011}, a, LIMITS)["verdict"] == "miss"


def test_guard_state_budget_and_cache_identity(tmp_path):
    path = tmp_path / "auth.json"
    auth = {
        "id": "M01-r2",
        "reviewed": PLAN["reviewed"],
        "status": "STATIC ONLY",
        "max_states": 12,
        "budget_s": 900,
    }
    pin(path, auth)
    assert check_hold(path) == auth
    with pytest.raises(ValueError, match="identity"):
        pin(path, {**auth, "model": "other"})
    for change in [{"id": "M01-r1"}, {"status": "AWAITING OWNER REVIEW"}, {"reviewed": "changed"}]:
        path.write_text(json.dumps({**auth, **change}))
        with pytest.raises(ValueError, match="hold"):
            check_hold(path)
    assert not eligible([{"complete": False}], 0)
    assert not eligible([{"complete": True}] * 12, 30)
    assert not eligible([], 900)
    assert eligible([{"complete": True}] * 11, 899)
    assert digest([auth, PLAN]) != digest([auth, {**PLAN, "model": "other"}])


def test_reproduce_r1_boundary_from_public_matrices():
    diag = read("r1-diagnosis.json")
    for k in ("pilot", "refine"):
        r = diag[k]
        assert r["peak_a"][3] > 0.18 and r["peak_us"] < r["cmd_us"] < r["gate_us"]
        before, after = r["boundary"][4:6]
        assert before["full_min_uh"] > 0 > after["full_min_uh"]
        assert after["active_min_uh"] > 0
        for row in (before, after):
            out = spectrum(
                np.array(row["full_uh"]) * 1e-6,
                np.array(row["amps"]) > 0,
                50e-9 if k == "refine" else 100e-9,
                0.08641005838099879,
            )
            assert out["active_min_uh"] == pytest.approx(row["active_min_uh"])
            assert np.allclose(out["reconstructed_pivots_uh"][:3], row["reconstructed_pivots_uh"][:3])


def test_committed_calibration_failure_and_partial_predictions():
    reg = read("registration.json")
    cal, blind = registered()
    assert reg["calibration"] == cal and reg["blind"] == blind
    result = read("result.json")
    fields = result["calibration"]
    assert [{k: x[k] for k in ("label", "amps", "tick")} for x in fields] == cal
    q = reg["known"] + blind
    assert len({(x["tick"], tuple(x["amps"])) for x in q + cal}) == 15
    with pytest.raises(ValueError, match="nonpositive saturation energy"):
        freeze(fields, q)
    predicted = freeze(fields, reg["known"])
    for row in result["regression"]:
        label = row["label"]
        p = predicted[label]
        measured = assess(label, p, row["field"], LIMITS)
        assert measured["verdict"] == row["verdict"] == "pass"
        assert np.allclose(measured["delta_wb"], row["delta_wb"])
        opened = np.array(p["amps"]) == 0
        assert abs(p["psi"][opened][0]) > 1e-4
    first = fields[0]
    assert np.linalg.eigvalsh(first["h"])[0] > 0
    i = np.array(first["amps"])
    assert i @ (first["psi"] - np.array(first["h"]) @ i) == pytest.approx(-0.0002303182390753883)
    assert result["verdict"] == "miss" and result["blind_verdict"] == "unresolved"
    assert not result["blind"] and not result["complete_freeze"] and result["shaft_w"] is None


def test_ledger_is_bound_to_the_failed_model_and_each_field():
    import hashlib

    registration = read("registration.json")
    fields = read("result.json")["calibration"]
    key = digest(
        [read("identity.json"), hashlib.sha256((DATA / "registration.json").read_bytes()).hexdigest()]
    )
    assert read("result.json")["key"] == key
    assert read("identity.json")["plan"] == PLAN
    log = read("ledger.json")
    for e, c, f in zip(log, registration["calibration"], fields, strict=True):
        assert e["key"] == digest([key, c])
        assert e["sha"] == hashlib.sha256((json.dumps(f, indent=2) + "\n").encode()).hexdigest()
    assert len(log) == 8 and sum(e["seconds"] for e in log) < 900
