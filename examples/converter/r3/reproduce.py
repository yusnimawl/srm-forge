"""Verify the reviewed artifacts and compare independent arithmetic with r2 selection."""

import hashlib
import json
from pathlib import Path

import numpy as np

from ..r2.checks import freeze

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "docs/validation/drive-lab/feasibility"
OLD = BASE / "m01-r2"
REVIEWED = "3277e9335ac9f846d32133a516f872eed4d6a0e2"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def archived():
    old = read(OLD / "manifest.json")
    for f, v in old["artifacts"].items():
        require(sha(OLD / f) == v, "r2 artifact drift: " + f)
    identity = read(OLD / "identity.json")
    for f, v in identity["source"].items():
        require(sha(ROOT / "examples/converter" / f) == v, "code drift: " + f)
    for f, v in old["code_sha256"].items():
        folder = "tests/app" if f.startswith("test_") else "examples/converter"
        require(sha(ROOT / folder / f) == v, "wrapper drift")
    reg = read(OLD / "registration.json")
    data = read(OLD / "result.json")
    ledger = read(OLD / "ledger.json")
    fields = data["calibration"]
    require(len(ledger) == 8 and len(reg["loaded"]) == 52 and not data["blind"], "unexpected evidence")
    for f, r, q in zip(fields, ledger, reg["calibration"], strict=True):
        require({k: f[k] for k in q} == q and r["complete"], "input mismatch")
        require(
            hashlib.sha256((json.dumps(f, indent=2) + "\n").encode()).hexdigest() == r["sha"], "field drift"
        )
        require(
            hashlib.sha256(json.dumps([data["key"], q], sort_keys=True).encode()).hexdigest() == r["key"],
            "key",
        )
    return fields, reg


def terms(r):
    i = np.array(r["amps"])
    h = np.array(r["h"])
    h = (h + h.T) / 2
    v = r["psi"] - h @ i
    return h, v, i @ v


def formula(r, i):
    h, v, d = terms(r)
    require(d > 0, "nonpositive D")
    s = i @ v / d
    t = abs(s)
    g = s * (2 - t) if t < 1 else np.sign(s)
    area = t * t - t**3 / 3 if t < 1 else t - 1 / 3
    L = h + np.outer(v, v) * (2 * (1 - t) / d if t < 1 else 0)
    return i @ h @ i / 2 + d * area, h @ i + v * g, np.linalg.eigvalsh(L)[0] * 1e6


def reproduce(fields):
    out = {}
    for a, b in zip(fields[::2], fields[1::2], strict=True):
        name = a["label"].rsplit("-", 1)[0]
        i, j = np.array(a["amps"]), np.array(b["amps"])
        mid = (i + j) / 2
        d = (j - i) / np.linalg.norm(j - i)
        rec = {
            "tick": a["tick"],
            "D_mj": [terms(r)[2] * 1000 for r in (a, b)],
            "fe_min_uh": [np.linalg.eigvalsh(terms(r)[0])[0] * 1e6 for r in (a, b)],
        }
        out[name] = rec
        if min(rec["D_mj"]) <= 0:
            try:
                freeze([a, b], [a])
            except ValueError as error:
                require(str(error) == "nonpositive saturation energy", "unexpected r2 rejection")
                rec["failure"] = str(error)
                continue
            raise ValueError("r2 accepted negative D")
        w0, p0, e0 = formula(a, mid)
        w1, p1, e1 = formula(b, mid)
        rec.update(gap_mj=(w1 - w0) * 1e3, gap_mwb=(p1 - p0) * 1e3, minima_uh=[e0, e1], steps=[])
        for step in (0.1, 0.01, 0.001):
            pair = []
            for direction in (-1, 1):
                x = mid + direction * step * d
                center = min((a, b), key=lambda r: np.linalg.norm(x - r["amps"]))
                p = formula(center, x)[1]
                actual = freeze([a, b], [{"label": "q", "tick": a["tick"], "amps": x}])["q"]
                require(
                    actual["center"] == center["label"] and max(abs(p - actual["psi"])) < 1e-13, "selector"
                )
                pair.append(p)
            rec["steps"].append(
                {
                    "step_a": step,
                    "work_uj": 2 * step * d @ (pair[1] - pair[0]) * 1e6,
                    "linkages_mwb": np.array(pair) * 1000,
                }
            )
    return out
