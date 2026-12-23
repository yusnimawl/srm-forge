"""Portable static checks from the public r2 and r3 archives only."""

import ast
import json
import subprocess
import sys

import numpy as np
import pytest

from examples.converter.r3.model import OMEGA, PITCH, Potential, coefficients
from examples.converter.r3.reproduce import BASE, archived, read, reproduce, sha
from examples.converter.r3.run import HERE, REVIEWED, digest, execute, files
from examples.converter.r3.validate import Audit

DATA = BASE / "m01-r3"


@pytest.fixture(scope="module")
def model():
    return Potential(read(DATA / "coefficients.json"))


def test_saved_only_dependency_boundary(tmp_path):
    # Inspect the entire application dependency closure and forbid dynamic dispatch.
    permitted = {
        "argparse",
        "contextlib",
        "fcntl",
        "hashlib",
        "json",
        "os",
        "pathlib",
        "resource",
        "shutil",
        "sqlite3",
        "sys",
        "time",
        "numpy",
        "dataclasses",
        "math",
        "model",
        "checks",
        "reproduce",
        "validate",
    }
    for p in [
        *HERE.glob("*.py"),
        *(HERE.parent / "r2" / f for f in ("__init__.py", "model.py", "checks.py")),
    ]:
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert node.module and node.module.split(".")[-1] in permitted
            if isinstance(node, ast.Import):
                assert all(x.name in permitted for x in node.names)
            if isinstance(node, ast.Call):
                assert getattr(node.func, "id", "") not in {"__import__", "eval", "exec", "compile"}
                assert not getattr(node.func, "attr", "").startswith(
                    ("spawn", "posix_spawn", "execl", "execv", "fork", "system", "popen")
                )
    # In a fresh interpreter, deny solver imports and native process creation during registration.
    probe = """
import sys, pathlib, numpy
def block(name,args):
    if name in {"os.system","os.fork","os.exec","os.posix_spawn","subprocess.Popen"}:
        raise AssertionError(name)
    if name=="import" and args[0].startswith(("srm","ngsolve","gmsh","examples.converter.m01",
            "examples.converter.r2.run","examples.converter.field","examples.capability","multiprocessing")):
        raise AssertionError(args[0])
sys.addaudithook(block)
from examples.converter.r3.run import register
register(pathlib.Path(sys.argv[1]))
"""
    subprocess.run([sys.executable, "-c", probe, str(tmp_path)], check=True)
    assert read(tmp_path / "freeze.json")["plan"] == read(DATA / "freeze.json")["plan"]


def test_review_hold_and_interruption_are_durable(tmp_path):
    hold = tmp_path / "hold.json"
    for rev, status in [("M01-r2", "SAVED ONLY"), ("M01-r3", "AWAITING OWNER REVIEW")]:
        root = tmp_path / rev
        root.mkdir()
        hold.write_text(json.dumps({"status": status, "id": rev, "reviewed": REVIEWED, "root": str(root)}))
        with pytest.raises(ValueError, match="authorization"):
            execute(root, hold, "score")
        stop = read(root / "score-status.json")
        assert stop["status"] == "unresolved" and "authorization" in stop["stop"]
        assert not (root / "predictions.json").exists()


def test_exact_r2_failures_and_r3_reversals():
    fields, _ = archived()
    old = reproduce(fields)
    assert old["turn_on"]["D_mj"] == pytest.approx([-0.230318239, 0.762924786])
    assert old["critical"]["gap_mj"] == pytest.approx(-180.870185)
    assert old["critical"]["gap_mwb"][1] == pytest.approx(-0.12174436)
    result = read(DATA / "result.json")
    for section in result["segments"]:
        name = section["name"]
        if name != "turn_on":
            assert old[name]["steps"][1]["work_uj"] < 0
        for loc in section["boundaries"].values():
            for row in loc["sides"]:
                assert row["work_uj"] > row["threshold_uj"] + row["resolution_uj"]
                for k in ("left", "right"):
                    assert row[k]["min_uh"] > 1 and row[k]["active_min_uh"] > 1
            assert np.all(np.array(loc["jump"]) < read(DATA / "freeze.json")["plan"]["jump"])
    assert old["critical"]["steps"][1]["work_uj"] == pytest.approx(-2.26522231)


@pytest.mark.parametrize("D", [-1e-4, -1e-14, 0.0, 1e-14, 1e-4])
def test_limit_at_both_signs_and_zero(D):
    # A synthetic linear tangent with a signed perturbation, no field calls.
    h = np.eye(4) * 0.001
    a = np.array([10.0, 0, 0, 0])
    b = np.array([20.0, 0, 0, 0])
    rows = [{"tick": 0, "amps": i, "nm": 0.0, "h": h, "psi": h @ i + D * i / (i @ i)} for i in (a, b)]
    p = Potential(coefficients(rows, []))
    for i in [a, b]:
        _, psi, H, _ = p.state(0.0, i)
        assert np.allclose(psi, h @ i + D * i / (i @ i), atol=1e-14)
        assert np.allclose(H, h)
    _, flux, L, _ = p.state(0.0, (a + b) / 2)
    assert np.all(np.isfinite(flux)) and np.linalg.eigvalsh(L)[0] > 1e-6
    assert abs(flux[0] - 0.015) < 2e-5


def test_independent_longitudinal_cubic_and_angular_wrap(model):
    fields, _ = archived()
    for a, b in zip(fields[::2], fields[1::2], strict=True):
        x = np.array(a["amps"])
        d = b["amps"] - x
        angle = a["tick"] * PITCH / 208
        # The longitudinal energy integral makes the 5th-order term vanish on this line.
        for t in np.linspace(0, 1, 33):
            predicted = (1 - 3 * t * t + 2 * t**3) * (d @ a["psi"]) + (3 * t * t - 2 * t**3) * (d @ b["psi"])
            predicted += t * (1 - t) ** 2 * (d @ a["h"] @ d) + t * t * (t - 1) * (d @ b["h"] @ d)
            w, psi, h, tau = model.state(angle, x + t * d)
            assert d @ psi == pytest.approx(predicted, abs=1e-12)
            assert np.linalg.eigvalsh(h)[0] > 1e-6
            assert tau == pytest.approx((1 - t) * a["nm"] + t * b["nm"], abs=1e-10)
            assert model.state(angle + PITCH, x + t * d)[0] == pytest.approx(w, abs=1e-11)


def test_critical_midpoint_and_open_phases(model):
    i = np.array([38.8, 59.0, 67.2, 0.0])
    tick = 36 * PITCH / 208
    for step in [0.1, 0.01, 0.001]:
        d = np.array([0, step, 0, 0])
        left, right = [model.state(tick, i + delta)[1] for delta in (-d, d)]
        assert (right - left) @ (2 * d) > 1e-6 * (2 * d) @ (2 * d)
        assert left[3] != 0 and right[3] != 0
    _, reg = archived()
    for row in reg["known"]:
        i = np.array(row["amps"])
        _, p, h, t = model.state(row["tick"] * PITCH / 208, i)
        assert np.max(abs(p - row["psi"])) <= 0.001 and abs(t - row["nm"]) * OMEGA <= 250
        assert abs(p[i == 0][0]) > 1e-4
        assert np.max(abs(h - h.T)) < 1e-11


def test_zero_pitch_and_uncertainty(model):
    f = read(DATA / "freeze.json")
    audit = Audit(model, f["plan"], f["limits"])
    for theta in np.linspace(0, PITCH, 209):
        w, p, h, t = model.state(theta, np.zeros(4))
        assert w == t == 0 and not p.any() and np.linalg.eigvalsh(h)[0] > 1e-6
    audit.metric("directional_uh", 1.01, "fixture", 0.02, limit=1.0, lower=True)
    assert "directional_uh" in audit.unknown and audit.verdict() == "unresolved"
    audit.metric("min_eigen_uh", 0.4, "fixture", lower=True)
    assert audit.verdict() == "miss"


def test_frozen_inputs_and_prediction_order():
    f = read(DATA / "freeze.json")
    r = read(DATA / "result.json")
    assert files() == f["identity"]["code"]
    assert r["freeze"] == sha(DATA / "freeze.json")
    assert sha(DATA / "coefficients.json") == f["coefficients"]
    assert r["verdict"] == "pass" and not r["unresolved"] and not r["misses"]
    assert len(r["loaded"]) == 52 and len(r["calibration"]) == 8 and len(r["regression"]) == 3
    assert r["blind_reference_count"] == 0
    assert r["prediction_sha256"] == sha(DATA / "predictions.json")
    _, reg = archived()
    for q, item in zip(reg["blind"], read(DATA / "predictions.json"), strict=True):
        assert digest(item["prediction"]) == item["sha256"]
        assert q == {k: item["prediction"][k] for k in q}
