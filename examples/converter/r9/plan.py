from pathlib import Path

from ..r5.run import BASE, digest, persist, read, require, sha
from ..r5.run import PLAN as OLD

PARENT = "d1f2b656ddc6fe54ebbfa06d4f1e37072abd0ad3"
HERE = Path(__file__).parent


def generate():
    inputs = {}
    states = []
    for s in OLD["states"]:
        f = BASE / "m01-r5" / (s["label"] + "-check.json")
        inputs[str(f.relative_to(BASE))] = sha(f)
        c = read(f)["physical"]
        pred = {
            **{k: s[k] for k in ("label", "tick", "amps", "theta")},
            **{k: c[k] for k in ("psi", "nm", "h")},
            "joule": c["coenergy"],
        }
        states.append(
            {
                **s,
                "grid": 1248,
                "prediction": pred,
                "control": c,
                "sha256": digest(pred),
            }
        )
    for f in [BASE / "m01-r6/manifest.json", BASE / "m01-r2/registration.json"]:
        inputs[str(f.relative_to(BASE))] = sha(f)
    return {
        **OLD,
        "revision": "M01-r9",
        "parent": PARENT,
        "inputs": inputs,
        "model": sha(HERE / "reduced.py"),
        "budget_s": 360,
        "states": states,
        "stop": "Repeat controls only. Require r5 tolerances. Stop on guard, invalid evidence or mismatch. No retries.",
        "basis": "Two center snapshots vs all six. Four current sensitivities each. No shifted zero. No sampled quadrature. Test both r6 pairs, r4 critical, overlap and r1 frozen_neighbor as regressions. No switched replay.",
    }


if __name__ == "__main__":
    require(not (HERE / "plan.json").exists(), "prior plan")
    persist(HERE / "plan.json", generate())
