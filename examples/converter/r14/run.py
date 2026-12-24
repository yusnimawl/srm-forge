"""Guarded first-pulse experiment only. The successor command is unreachable."""

import contextlib
import fcntl
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

from ..r12.rebuild import STEP, restore
from ..r13.run import BASE, ROOT, git, persist, read, require, resources, sha
from .bridge import HERE, SIL, bridge, command, currents, step

OUT = ROOT / "runs/m01-r14"
PARENT = "016802197a51fc3a414e06aa9a8e064705bb1de7"
CFG = read(BASE / "m01/manifest.json")
R = CFG["winding"]["resistance"]
RATE = 208 * 1896.18


def guards():
    return {
        "parent": PARENT,
        "inputs": {
            k: sha(BASE / k)
            for k in [
                "m01/manifest.json",
                "m01-r12/manifest.json",
                "m01-r13/manifest.json",
            ]
        },
        "source": {
            str(f.relative_to(ROOT)): sha(f)
            for f in [
                HERE / "gates.c",
                HERE / "bridge.py",
                HERE / "run.py",
                SIL / "sim/srm_converter.c",
                SIL / "plant/srm_plant.c",
                ROOT / "examples/converter/r12/patch.py",
            ]
        },
        "steps_ns": [200, 100, 50],
        "offset": 0,
        "end_ns": 120600,
        "budget_s": 60,
        "max_probe_deviation_a": 0.15,
        "min_tick": 29.8,
        "max_tick": 47.57,
        "active": "BCD",
        "max_a": [0, 3, 7.4, 24],
    }


def current_guard(plan, tick, active, i, age, H):
    require(plan["min_tick"] <= tick <= plan["max_tick"], "angle")
    require(
        active.tolist() == [False, True, True, True]
        and np.all(i >= 0)
        and np.all(i <= plan["max_a"]),
        "current",
    )
    forecast = np.linalg.solve(H[1:, 1:], np.full(3, 293 * age))
    d = abs(i[1:] - forecast).max()
    require(d <= plan["max_probe_deviation_a"], "outside provisional tube")
    return d


def all_off(lib, ns):
    # Analytical zero solution of the passive, unbiased magnetostatic problem.
    lib.init(ns * 1e-9, 0)
    for n in range(int(np.ceil(1e9 / (1896.18 * ns)))):
        gates, v = step(lib, n * ns * 1e-9, [-1] * 4)
        require(not gates.any() and np.all(v < 0), "off-state path")
    return {
        "steps": n + 1,
        "gate_edges": 0,
        "zero_equilibrium": "no forward path at zero",
    }


def pulse(ns, lib, model, plan, check):
    dt = ns * 1e-9
    lib.init(dt, 0)
    i = np.zeros(4)
    flux = np.zeros(4)
    duty = -np.ones(4)
    integ = i.copy()
    pending = {}
    samples = []
    rows = []
    z = 0.0
    onset = None
    work = heat = mech = energy = 0.0
    for j in range(plan["end_ns"] // ns):
        instant = j * ns
        if j % 100 == 0:
            check()
        if instant % 50000 == 25000:
            req, integ, adc = command(instant * 1e-9, i, integ, CFG)
            pending[instant + 50000] = req
            samples.append(
                {"ns": instant, "samples": adc, "requested": req, "integrator": integ}
            )
        duty = pending.pop(instant, duty)
        gates, v = step(lib, instant * 1e-9, duty)
        if not gates.any():
            require(onset is None and not i.any() and not flux.any(), "off")
            continue
        if onset is None:
            onset = instant
        require(
            onset == 75600 and gates.tolist() == [0, 3, 3, 3] and instant < 120600,
            "unexpected gates",
        )
        age = (instant + ns - onset) * 1e-9
        tick = (instant + ns) * 1e-9 * RATE
        require(plan["min_tick"] <= tick <= plan["max_tick"], "angle")
        H = model.curve(tick * STEP)
        target = flux + dt * (v - 0.5 * R * i)
        M = H + 0.5 * dt * R * np.eye(4)
        x, res, active = currents(M, target)
        act = H[np.ix_(active, active)]
        pivots = np.diag(np.linalg.cholesky(M[np.ix_(active, active)])) ** 2
        diag = {
            "ns": instant + ns,
            "tick": tick,
            "amps": x,
            "flux": H @ x,
            "residual": res,
            "matrix": H,
            "conducting": act,
            "pivots": pivots,
        }
        try:
            require(
                abs(H - H.T).max() < 1e-11
                and np.linalg.eigvalsh(H)[0] > 1e-6
                and pivots.min() > 1e-6,
                "tangent",
            )
            delta = current_guard(plan, tick, active, x, age, H)
        except ValueError:
            persist(OUT / "rejected.json", diag)
            raise
        z = max(z, delta)
        state = model.state(tick, x)
        avg = 0.5 * (x + i)
        work += dt * avg @ v
        heat += dt * R * (avg @ avg)
        mech += (
            0.5
            * dt
            * 18961.8
            * np.pi
            / 30
            * (state["nm"] + (rows[-1]["nm"] if rows else 0))
        )
        energy = state["joule"]
        i, flux = x, state["psi"]
        rows.append(
            {
                **diag,
                "nm": state["nm"],
                "requested": duty,
                "gates": gates,
                "candidate_v": v,
                "distance_a": delta,
            }
        )
    require(len(rows) * ns == 45000, "pulse length")
    balance = (work - heat - mech - energy) / 45e-6
    require(abs(balance) <= 5, "energy balance")
    a = np.array([x["amps"] for x in rows])
    previous = np.vstack([np.zeros(4), a[:-1]])
    return {
        "ns": ns,
        "samples": samples,
        "onset_ns": onset,
        "peak_a": a.max(axis=0),
        "rms_a": np.sqrt(
            ((a * a + previous * previous) * 0.5).sum(axis=0) * ns / plan["end_ns"]
        ),
        "bus_j": work * 295 / 293,
        "device_j": work * 2 / 293,
        "terminal_j": work,
        "heat_j": heat,
        "converted_j": mech,
        "stored_j": energy,
        "balance_w": balance,
        "max_distance_a": z,
        "states": [rows[int(t / ns) - 1] for t in (5000, 24000, 45000)],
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
            "revision": "M01-r14",
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
        },
        "authorization",
    )
    start = time.monotonic()
    status = OUT / "receipt.json"
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{j}" for j in range(5, 14)]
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
            receipt["off"] = {str(ns): all_off(lib, ns) for ns in [100, 50]}
            for ns in plan["steps_ns"]:
                check()
                receipt["attempts"].append(ns)
                persist(status, receipt)
                result, trace = pulse(ns, lib, model, plan, check)
                persist(OUT / f"trace-{ns}.json", trace)
                persist(OUT / f"result-{ns}.json", result)
            receipt["stop"] = "first pulse limit"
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
