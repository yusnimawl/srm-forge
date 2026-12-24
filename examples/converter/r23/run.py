"""Guarded 20 kHz cold start with the field-backed moving current center."""

import contextlib
import fcntl
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from ..r14.bridge import bridge, command, currents, step
from ..r18.run import (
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
from ..r18.run import guards as previous
from ..r22.model import STEP, Startup

HERE = Path(__file__).parent
PARENT = "f0863eee480bbf5e026b6c985dd90a3c97c4e658"
OUT = ROOT / "runs/m01-r23"


def guards():
    old = previous()
    src = [HERE / "run.py", HERE.parent / "r20/path.py", HERE.parent / "r22/model.py"]
    return {
        **old,
        "parent": PARENT,
        "start_ns": 0,
        "end_ns": 225000,
        "max_a": [0, 3.6, 10.3, 55],
        "max_displacement_a": 2.0,
        "source": {**old["source"], **{str(p.relative_to(ROOT)): sha(p) for p in src}},
        "inputs": {
            **old["inputs"],
            **{
                f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
                for k in (18, 19, 20, 21, 22)
            },
        },
    }


def coeff(m, ns):
    tick = ns / 1000 * 1e-6 * RATE
    t = tick * STEP
    if t < m.x[0]:
        return tick, m.zero.curve(t), np.zeros(4), None
    require(t <= m.x[-1], "last angle")
    H = m.H(t)
    u = m.u(t)
    return tick, H, m.p(t) - H @ u, u


def root(m, instant, ns, i, flux, v):
    # B current at the end of the returning interval is exactly zero.
    def residual(s):
        dt = s * 1e-9
        _, H, b, _ = coeff(m, instant + s)
        M = H + np.eye(4) * dt * R / 2
        target = flux + dt * (v - R * i / 2) - b
        x = np.linalg.solve(M[2:, 2:], target[2:])
        return M[1, 2:] @ x - target[1]

    require(residual(0) < 0 <= residual(ns), "bracket")
    return instant + brentq(residual, 0, ns, xtol=1e-6)


def pulse(ns, lib, model, plan, check):
    dt = ns * 1e-9
    lib.init(dt, 0)
    i = np.zeros(4)
    flux = i.copy()
    torque = 0.0
    integ = i.copy()
    duty = -np.ones(4)
    pending = {}
    rows = []
    samples = []
    incoming = returned = loss = cu = work = converted = 0.0
    extinct = None
    peak = np.zeros(4)
    square = np.zeros(4)
    for instant in range(0, plan["end_ns"], ns):
        if instant // ns % 100 == 0:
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
        if instant < 75600:
            require(not gates.any() and not i.any() and not flux.any(), "initial")
            continue
        before = instant < plan["turnoff_ns"]
        require(gates.tolist() == [0, 3 if before else 0, 3, 3], "gates")
        end = instant + ns
        tick, H, b, center = coeff(model, end)
        M = H + np.eye(4) * R * dt / 2
        x, res, active = currents(M, flux + dt * (v - R * i / 2) - b)
        mask = np.ix_(active, active)
        diag = {
            "ns": end,
            "tick": tick,
            "amps": x,
            "flux": H @ x + b,
            "matrix": H,
            "conducting": H[mask],
            "residual": res,
            "pivots": np.diag(np.linalg.cholesky(M[mask])) ** 2,
            "requested": duty,
            "gates": gates,
            "candidate_v": v,
        }
        try:
            require(
                np.all(x <= plan["max_a"]) and x[0] == 0 and np.all(x[2:] > 0),
                "current",
            )
            require(min(diag["pivots"]) > 1e-6, "pivots")
            distance = 0 if center is None else np.linalg.norm(x - center)
            require(distance <= plan["max_displacement_a"], "outside supported region")
            s = model.state(tick, x)
            require(np.max(abs(s["psi"] - diag["flux"])) < 1e-12, "inversion")
            if not active[1] and extinct is None:
                require(not before and i[1] > 0, "return path")
                extinct = root(model, instant, ns, i, flux, v)
            require(extinct is None or not active[1], "reconduction")
        except ValueError:
            persist(OUT / "rejected.json", diag)
            raise
        mean = (i + x) / 2
        incoming += dt * 295 * mean[gates == 3].sum()
        returned += dt * 295 * mean[gates == 0].sum()
        loss += dt * 2 * mean.sum()
        square += dt * (i * i + i * x + x * x) / 3
        peak = np.maximum(peak, x)
        work += dt * mean @ v
        converted += dt * (torque + s["nm"]) * 18961.8 * np.pi / 60
        torque = s["nm"]
        rows.append({**diag, "nm": torque, "distance_a": distance})
        i, flux = x, s["psi"]
    require(extinct is not None and returned > 0, "no extinction")
    energy = i @ flux - s["joule"]
    cu = R * square.sum()
    balance = (work - cu - energy - converted) / 225e-6
    require(
        abs(balance) <= 5 and abs(incoming - returned - work - loss) < 1e-10, "closure"
    )
    return {
        "ns": ns,
        "extinction_ns": extinct,
        "samples": samples,
        "max_distance_a": max(r["distance_a"] for r in rows),
        "peak_a": peak,
        "rms_a": np.sqrt(square / 225e-6),
        "incoming_j": incoming,
        "return_j": returned,
        "device_j": loss,
        "heat_j": cu,
        "terminal_j": work,
        "stored_j": energy,
        "converted_j": converted,
        "balance_w": balance,
        "snapshots": [
            {
                k: r[k]
                for k in ("ns", "tick", "amps", "flux", "nm", "gates", "distance_a")
            }
            for r in rows
            if r["ns"] % 1000 == 0 or abs(r["ns"] - extinct) <= ns or r["ns"] == 125200
        ],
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
            "revision": "M01-r23",
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
        },
        "authorization",
    )
    start = time.monotonic()
    status = OUT / "receipt.json"
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{j}" for j in range(5, 23)]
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
            model = Startup()
            lib = bridge(OUT)
            for ns in plan["steps_ns"]:
                check()
                receipt["attempts"].append(ns)
                persist(status, receipt)
                result, trace = pulse(ns, lib, model, plan, check)
                persist(OUT / f"trace-{ns}.json", trace)
                persist(OUT / f"result-{ns}.json", result)
            receipt["stop"] = "225 us limit"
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
