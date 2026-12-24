"""Restart the r14 endpoint for the first B return and extinction only."""

import contextlib
import fcntl
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

from ..r14.bridge import bridge, command, currents, step
from ..r14.run import (
    BASE,
    CFG,
    RATE,
    ROOT,
    R,
    git,
    persist,
    read,
    require,
    resources,
    sha,
)
from ..r14.run import guards as previous
from ..r15.patch import STEP, restore

HERE = Path(__file__).parent
OUT = ROOT / "runs/m01-r18"
PARENT = "15f6ff639bb91323d78d8c75b472ae033b589fa4"


def guards():
    old = previous()
    source = [HERE / "run.py", HERE.parent / "r15/patch.py"]
    return {
        "parent": PARENT,
        "budget_s": 60,
        "offset": 0,
        "steps_ns": old["steps_ns"],
        "start_ns": 120600,
        "end_ns": 180600,
        "turnoff_ns": 125200,
        "max_a": [0, 3.5, 9.6, 51.3],
        "max_displacement_a": 0.5,
        "inputs": {
            **old["inputs"],
            **{
                k: sha(BASE / k)
                for k in [
                    "m01-r14/manifest.json",
                    "m01-r15/manifest.json",
                    "m01-r17/manifest.json",
                    *(f"m01-r14/result-{n}.json" for n in old["steps_ns"]),
                ]
            },
        },
        "source": {
            **old["source"],
            **{str(p.relative_to(ROOT)): sha(p) for p in source},
        },
    }


def forecast(end, H):
    age = (end - 75600) * 1e-9
    reverse = max(0, end - 125200) * 1e-9
    target = np.array([-297 * age, 293 * age - 590 * reverse, 293 * age, 293 * age])
    return currents(H, target)[0]


def check_state(plan, diag):
    end = diag["ns"]
    x = diag["amps"]
    H = diag["matrix"]
    require(
        plan["start_ns"] <= end <= plan["end_ns"]
        and np.all(x >= 0)
        and np.all(x <= plan["max_a"])
        and np.all(x[2:] > 0),
        "domain",
    )
    require(
        abs(H - H.T).max() <= 1e-11
        and np.linalg.eigvalsh(H)[0] > 1e-6
        and min(diag["pivots"]) > 1e-6,
        "matrix",
    )
    d = abs(forecast(end, H) - x).max()
    require(d <= plan["max_displacement_a"], "departure")
    return d


def resume(ns, lib, m, plan):
    src = BASE / f"m01-r14/result-{ns}.json"
    require(
        sha(src) == read(BASE / "m01-r14/manifest.json")["artifacts"][src.name],
        "source",
    )
    saved = read(src)
    last = saved["states"][-1]
    require(last["ns"] == plan["start_ns"] and saved["ns"] == ns, "restart")
    H = m.curve(last["tick"] * STEP)
    np.testing.assert_allclose(last["matrix"], H, rtol=0, atol=1e-14)
    np.testing.assert_allclose(H @ last["amps"], last["flux"], rtol=0, atol=1e-14)
    # Replay only the saved commands to recover SIL counters.
    lib.init(ns * 1e-9, 0)
    for n in range(0, last["ns"], ns):
        duty = saved["samples"][0]["requested"] if n >= 75000 else [-1] * 4
        g, _ = step(lib, n * 1e-9, duty)
        require(g.tolist() == ([0, 3, 3, 3] if n >= 75600 else [0] * 4), "gate replay")
    return saved, last


def pulse(ns, lib, model, plan, check):
    saved, last = resume(ns, lib, model, plan)
    i = np.array(last["amps"])
    flux = np.array(last["flux"])
    torque = last["nm"]
    integ = np.array(saved["samples"][-1]["integrator"])
    pending = {125000: saved["samples"][-1]["requested"]}
    duty = last["requested"]
    dt = ns * 1e-9
    rows = []
    samples = []
    incoming = returned = loss = cu = work = converted = 0.0
    extinct = None
    for instant in range(plan["start_ns"], plan["end_ns"], ns):
        if len(rows) % 100 == 0:
            check()
        if instant % 50000 == 25000:
            u, integ, adc = command(instant * 1e-9, i, integ, CFG)
            pending[instant + 50000] = u
            samples.append(
                {
                    "ns": instant,
                    "amps": i,
                    "adc": adc,
                    "request": u,
                    "integrator": integ,
                }
            )
        duty = pending.pop(instant, duty)
        gates, v = step(lib, instant * 1e-9, duty)
        before = instant < plan["turnoff_ns"]
        require(gates.tolist() == [0, 3 if before else 0, 3, 3], "gates")
        end = instant + ns
        tick = end * 1e-9 * RATE
        H = model.curve(tick * STEP)
        M = H + np.eye(4) * R * dt / 2
        x, res, active = currents(M, flux + dt * (v - R * i / 2))
        mask = np.ix_(active, active)
        diag = {
            "ns": end,
            "tick": tick,
            "amps": x,
            "flux": H @ x,
            "matrix": H,
            "conducting": H[mask],
            "residual": res,
            "pivots": np.diag(np.linalg.cholesky(M[mask])) ** 2,
            "requested": duty,
            "gates": gates,
            "candidate_v": v,
        }
        try:
            distance = check_state(plan, diag)
            if not active[1] and extinct is None:
                require(not before and i[1] > 0, "return path")
                extinct = end
            require(extinct is None or not active[1], "unexpected reconduction")
        except ValueError:
            persist(OUT / "rejected.json", diag)
            raise
        s = model.state(tick, x)
        mean = (i + x) / 2
        incoming += dt * 295 * mean[gates == 3].sum()
        returned += dt * 295 * mean[gates == 0].sum()
        loss += dt * 2 * mean.sum()
        cu += dt * R * (i @ i + i @ x + x @ x) / 3
        work += dt * mean @ v
        converted += dt * (torque + s["nm"]) * 18961.8 * np.pi / 60
        torque = s["nm"]
        rows.append({**diag, "nm": torque, "distance_a": distance})
        i, flux = x, H @ x
    require(extinct is not None and returned > 0, "no extinction")
    energy = s["joule"] - saved["stored_j"]
    balance = (work - cu - energy - converted) / 60e-6
    require(
        abs(balance) <= 5 and abs(incoming - returned - work - loss) < 1e-10, "closure"
    )
    selected = {125200, 133600, 146600, 160600, 171600, 180600, extinct, extinct - ns}
    return {
        "ns": ns,
        "extinction_ns": extinct,
        "samples": samples,
        "max_distance_a": max(r["distance_a"] for r in rows),
        "peak_a": np.max([r["amps"] for r in rows], axis=0),
        "incoming_j": incoming,
        "return_j": returned,
        "device_j": loss,
        "heat_j": cu,
        "terminal_j": work,
        "storage_change_j": energy,
        "converted_j": converted,
        "balance_w": balance,
        "states": [r for r in rows if r["ns"] in selected],
    }, rows


def main():
    plan = read(HERE / "plan.json")
    hold = Path(os.environ["HOLD"])
    h = read(hold)
    require(
        "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ, "tests"
    )
    require(
        plan == guards()
        and git("rev-parse", "HEAD^") == PARENT
        and git("branch", "--show-current") == "codex/m01-converter-20khz"
        and not git("status", "--porcelain"),
        "source",
    )
    require(
        h["published"] == PARENT
        and not h["pending"]
        and not h.get("pause")
        and h["scope"] == "M01 only"
        and h["status"] == "M01 in progress — continuing autonomously"
        and h["cost_s"] + 60 <= 9000
        and h["case"] == CFG["winding"]["case_hash"]
        and h["motor"] == CFG["winding"]["motor_hash"]
        and sha(Path(h["brief"])) == h["mandate"]
        and h["permit"]
        == {
            "commit": git("rev-parse", "HEAD"),
            "revision": "M01-r18",
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
        },
        "authorization",
    )
    start = time.monotonic()
    status = OUT / "receipt.json"
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{j}" for j in range(5, 18)]
        for folder in prior:
            if (folder / "run.lock").exists():
                f = stack.enter_context((folder / "run.lock").open())
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check():
            monitor()
            require(
                read(hold) == h
                and not any((p / "pause").exists() for p in prior)
                and time.monotonic() - start < 60,
                "guard",
            )

        check()
        require(not status.exists(), "already attempted")
        receipt = {
            **{k: h["permit"][k] for k in ("commit", "plan")},
            "stop": "interrupted",
            "attempts": [],
        }
        persist(status, receipt)
        try:
            model = restore()
            lib = bridge(OUT)
            for ns in plan["steps_ns"]:
                check()
                receipt["attempts"].append(ns)
                persist(status, receipt)
                result, trace = pulse(ns, lib, model, plan, check)
                persist(OUT / f"trace-{ns}.json", trace)
                persist(OUT / f"result-{ns}.json", result)
            receipt["stop"] = "105 us limit"
        except BaseException as e:
            receipt["stop"] = str(e)
            raise
        finally:
            receipt.update(
                seconds=time.monotonic() - start,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            persist(status, receipt)


if __name__ == "__main__":
    main()
