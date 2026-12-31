"""Static paired controls only. Neither a trajectory nor a new magnetic fit."""

from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import numpy as np

from ..r5.field import point, score, setup
from ..r26 import cholesky
from ..r28.field import sample
from ..r28.run import verify
from ..r48.plan import OUT, PLAN, digest, generate, persist, read, require, sha
from ..r49.report import save
from .fast import compile_kernel, variant
from .guard import guarded

PIN = Path(__file__).with_name("controls.json")
MODES = ("baseline", "reuse", "fused")


def register(blocks=(1, 6, 11, 16, 21, 32), modes=MODES):
    pairs = []
    for j in blocks:
        folder = OUT / f"block-{j:02}"
        first = read(folder / "complete.json")["start"]
        f = next(
            f
            for f in sorted(folder.glob("n*.json"))
            if read(f).get("data", {}).get("start") == first
        )
        q = read(folder / "frozen.json")[0]
        raw = folder / (q["label"] + ".json")
        pairs.append(
            {
                "block": j,
                "placement": f.name,
                "placement_sha": sha(f),
                "probe": q,
                "reference_sha": sha(raw),
            }
        )
    return {
        "case": PLAN["case"],
        "pairs": pairs,
        "modes": modes,
        "limits": {
            "nm": 1e-7,
            "vw": 1e-7,
            "h": 1e-11,
            "psi": 1e-10,
            "energy": 1e-8,
            "coenergy": 1e-8,
        },
        "max_static_attempts": 2 * len(pairs) * len(modes),
        "cap_s": 600,
    }


def run(session):
    measure(session, read(PIN), register(), variant)


def measure(session, plan, expected, compare):
    modes = plan["modes"]
    require(
        digest(plan) == digest(expected)
        and version("cvxopt") == "1.3.3"
        and digest(generate()) == digest(PLAN),
        "pin",
    )
    kernel = compile_kernel(session)
    mesh, ref, _ = setup(PLAN)
    rows = []
    for j, pair in enumerate(plan["pairs"]):
        folder = OUT / f"block-{pair['block']:02}"
        src = read(folder / pair["placement"])
        old = src["data"]
        q = pair["probe"]
        ctrl = read(folder / (q["label"] + ".json"))
        require(
            digest(old) == src["digest"]
            and digest(ctrl["data"]) == ctrl["digest"]
            and digest(q["prediction"]) == q["sha256"],
            "inputs",
        )
        # Balance order effects. No reuse across modes or separate reference solves.
        for mode in modes[j % len(modes) :] + modes[: j % len(modes)]:
            for kind in ["placement", "validation"]:
                idx = len(rows)
                require(idx < plan["max_static_attempts"], "cap")
                persist(
                    session / f"{idx:02}.spent",
                    {"block": pair["block"], "mode": mode, "kind": kind},
                )
                ctx = mesh, ref, cholesky.adapter()
                with compare(mode, kernel) as profile:
                    start = perf_counter()
                    if kind == "placement":
                        diag = {}
                        sample(ctx, old, None, diag)
                        wall = perf_counter() - start
                        verify({**old, **diag})
                        a, b = diag["physical"], old["physical"]
                        require(
                            np.max(abs(np.subtract(diag["amps"], old["amps"]))) < 1e-7,
                            "current",
                        )
                        saved = old
                    else:
                        diag = point(ctx, q)
                        wall = perf_counter() - start
                        check = score(
                            {**PLAN, "mesh": [1248, 94231, 188247, 2496]},
                            q,
                            diag,
                            diag["mesh"],
                        )
                        require(check["verdict"] == "pass", "independent validation")
                        a, b = diag, ctrl["data"]
                        saved = b
                require(digest(diag["mesh"]) == digest(saved["mesh"]), "mesh")
                errors = {
                    k: float(np.max(abs(np.subtract(a[k], b[k]))))
                    for k in plan["limits"]
                }
                row = {
                    "block": pair["block"],
                    "mode": mode,
                    "kind": kind,
                    "wall_s": wall,
                    "iterations": diag["iterations"],
                    **{
                        k: profile[k]
                        for k in (
                            "hits",
                            "misses",
                            "setup_s",
                            "symbolic_s",
                            "tangent_s",
                            "numeric_s",
                            "backsolve_s",
                            "residual_s",
                        )
                    },
                    **errors,
                }
                persist(session / f"{idx:02}.json", {"row": row, "output": diag})
                require(
                    all(errors[k] <= v for k, v in plan["limits"].items())
                    and diag["iterations"] == saved["iterations"],
                    "accuracy",
                )
                rows.append(row)
                save(session / "benchmark.csv", rows)


if __name__ == "__main__":
    guarded("benchmark", 600, run)
