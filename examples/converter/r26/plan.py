"""Cross-check an alternate factorization on the same mesh at unchanged tolerance."""

from pathlib import Path

from ..r24.plan import BASE, ROOT, digest, persist, read, require, sha
from ..r24.plan import PLAN as OLD

PARENT = "b45ee53ef56089e9e2402e0e7ecf0c727f441e62"
HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r26"
CONTROLS = ((25, "t197-q1"), (24, "d-peak"), (17, "A4"), (17, "B5"), (10, "high"))


def generate():
    states = []
    inputs = {"m01/manifest.json": sha(BASE / "m01/manifest.json")}
    for k, label in CONTROLS:
        root = BASE / f"m01-r{k}"
        f = root / (label + ".json")
        c = root / (label + "-check.json")
        for p in (f, c, root / "ledger.json"):
            inputs[str(p.relative_to(BASE))] = sha(p)
        a = read(f)
        ctl = read(c)["physical"]
        q = {
            "label": label,
            "tick": a["tick"],
            "theta": a["theta"],
            "amps": a["requested"],
        }
        p = {
            **q,
            **{key: ctl[key] for key in ("nm", "psi", "h")},
            "joule": ctl["coenergy"],
        }
        states.append(
            {**q, "grid": 1248, "control": ctl, "prediction": p, "sha256": digest(p)}
        )
    return {
        **{
            k: OLD[k]
            for k in (
                "motor",
                "case",
                "limits",
                "solver",
                "units",
                "versions",
                "scale",
                "identity_j",
            )
        },
        "revision": "M01-r26",
        "parent": PARENT,
        "states": states,
        "attempts": len(states),
        "model": sha(HERE / "cholesky.py"),
        "budget_s": 165,
        "inputs": inputs,
        "cholesky": {"cvxopt": "1.3.3", "source": sha(HERE / "cholesky.py")},
        "control_abs": {
            "h": 1e-9,
            "psi": 1e-8,
            "nm": 1e-5,
            "vw": 1e-5,
            "coenergy": 1e-6,
            "energy": 1e-6,
        },
        "wheel_sha256": "25c5ae79420251f88c64233693c5f9819953f94db14cba97fd622a9fe8fe5156",
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "already registered")
    persist(HERE / "plan.json", generate())
PLAN = read(HERE / "plan.json") if (HERE / "plan.json").exists() else None
