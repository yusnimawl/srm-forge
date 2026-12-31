"""Use already captured fields only. Static, diagnostic, no reference worker."""

import os
import resource
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ..r9.pilot import decision, probes
from ..r9.reduced import SCALE, Reduced
from ..r10.run import (
    BASE,
    OUT,
    PLAN,
    geometry,
    git,
    persist,
    read,
    require,
    resources,
    setup,
    sha,
)
from .patch import interpolate

HERE = Path(__file__).parent
ORDER = read(HERE / "plan.json")
ROOT = OUT.parent / "m01-r11"


def cases():
    for name, q, r in probes():
        if name != "critical":
            yield name, q, r
    for q in PLAN["states"]:
        name = q["label"]
        yield name, q, read(BASE / f"m01-r10/{name}-check.json")["physical"]


def calculate(check):
    ctx = setup(PLAN)
    jets = {}
    for label in ORDER["basis"]:
        check()
        raw = read(BASE / f"m01-r10/{label}.json")
        f = OUT / (label + ".npz")
        require(
            sha(f) == raw["basis_sha"]
            and geometry(ctx[0], raw["theta"]) == raw["mesh"],
            "basis drift",
        )
        with np.load(f) as z:
            holder = SimpleNamespace(
                mesh=ctx[0], depth=ctx[1].machine.stack_length, V=z["V"]
            )
        _, d = Reduced.band(holder, raw["theta"])
        x = read(BASE / f"m01-r10/{label}-check.json")["physical"]
        require(abs(-0.5 * d[0, 0] - x["vw"]) < 1e-5, "band torque")
        jets[label] = {
            **x,
            "tick": raw["tick"],
            "amps": raw["requested"],
            "mixed": -SCALE["k"] * d[1:, 0],
        }
    persist(ROOT / "jets.json", jets)
    for method, labels in (
        ("Hermite", []),
        ("Wide", ORDER["basis"][:-1]),
        ("Enriched", ORDER["basis"]),
    ):
        check()
        result = {}
        model = Reduced(ctx, OUT, labels) if labels else None
        for name, q, r in cases():
            if name in labels or (not labels and name in ORDER["basis"][:-1]):
                continue
            check()
            start = time.monotonic()
            t = q["tick"]
            i = np.array(q["amps"])
            if model is None:
                a, b = ("lower", "upper") if t <= 36.5 else ("upper", "four")
                pred = interpolate(jets[a], jets[b], t, i)
            else:
                pred, _ = model.state(t, i)
            elapsed = time.monotonic() - start
            c = decision(pred, q, r, name)
            result[name] = {
                "seconds": elapsed,
                "prediction": pred,
                "verdict": c["verdict"],
            }
            persist(ROOT / (method + ".json"), result)
        del model


def main():
    start = time.monotonic()
    h = Path(os.environ["HOLD"])
    guard = read(h)
    require(
        guard["scope"] == "M01 only"
        and not guard.get("pause")
        and guard["cost_s"] + 240 <= 9000
        and guard["published"] == git("rev-parse", "HEAD") == ORDER["parent"]
        and not guard["pending"]
        and guard["analysis"] == sha(HERE / "plan.json")
        and not (ROOT / "receipt.json").exists(),
        "guard",
    )
    for k, v in ORDER["inputs"].items():
        require(sha(BASE / k) == v, "input drift")
    state = {"stop": "interrupted", "plan": sha(HERE / "plan.json")}
    with resources(OUT) as monitor:

        def check():
            monitor()
            require(
                read(h) == guard
                and time.monotonic() - start < 240
                and not any(
                    (OUT.parent / f"m01-r{j}/pause").exists() for j in range(5, 12)
                ),
                "pause",
            )

        check()
        persist(ROOT / "receipt.json", state)
        try:
            calculate(check)
            check()
            state["stop"] = "completed"
        except BaseException as e:
            state["stop"] = str(e)
            raise
        finally:
            state.update(
                seconds=time.monotonic() - start,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            persist(ROOT / "receipt.json", state)


if __name__ == "__main__":
    main()
