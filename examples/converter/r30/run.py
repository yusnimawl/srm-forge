"""Three time grids for the first fractional command after r23 startup."""

import contextlib
import fcntl
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

from ..r23.run import (
    BASE,
    CFG,
    RATE,
    ROOT,
    STEP,
    R,
    bridge,
    command,
    currents,
    git,
    persist,
    read,
    require,
    resources,
    sha,
    step,
)
from ..r23.run import guards as previous
from ..r29.rebuild import build, checks

HERE = Path(__file__).parent
PARENT = "1782de2f634cfbc39834349df04bec00147c2079"
OUT = ROOT / "runs/m01-r30"
START = 225000
STOP = 275000


def guards():
    old = previous()
    source = [
        HERE / "run.py",
        HERE.parent / "r29/model.py",
        HERE.parent / "r29/rebuild.py",
        HERE.parent / "r28/rebuild.py",
    ]
    return {
        **old,
        "parent": PARENT,
        "start_ns": START,
        "end_ns": STOP,
        "turnoff_ns": 225200,
        "max_a": [28, 0, 9.6, 52],
        "max_displacement_a": 0.779,
        "early_a": 0.032,
        "source": {
            **old["source"],
            **{str(p.relative_to(ROOT)): sha(p) for p in source},
        },
        "inputs": {
            **old["inputs"],
            **{
                f"m01-r{k}/manifest.json": sha(BASE / f"m01-r{k}/manifest.json")
                for k in range(23, 30)
            },
            **{
                f"m01-r23/result-{n}.json": sha(BASE / f"m01-r23/result-{n}.json")
                for n in old["steps_ns"]
            },
        },
    }


def seed(ns, lib):
    prev = read(BASE / f"m01-r23/result-{ns}.json")
    first = prev["snapshots"][-1]
    require(first["ns"] == START, "prior")
    lib.init(ns * 1e-9, 0)
    duty = -np.ones(4)
    pending = {}
    integ = np.zeros(4)
    for sample in prev["samples"]:
        t = sample["ns"]
        u, integ, adc = command(t * 1e-9, np.array(sample["amps"]), integ, CFG)
        require(
            np.array_equal(adc, sample["adc"])
            and np.array_equal(u, sample["request"])
            and np.array_equal(integ, sample["integrator"]),
            "sample",
        )
        pending[t + 50000] = u
    for t in range(0, START, ns):
        duty = pending.pop(t, duty)
        g, _ = step(lib, t * 1e-9, duty)
        require(
            g.tolist() == ([0] * 4 if t < 75600 else [0, 3 if t < 125200 else 0, 3, 3]),
            "prefix",
        )
    require(list(pending) == [START], "delay")
    return first, pending[START], integ


def timing(duty):
    half = (1 - duty[3]) * 25000
    return np.array(
        [START, START + 200, START + 600, 250000 - half + 200, 250000 + half + 600]
    )


def validate(d, plan):
    i = d["amps"]
    H = d["matrix"]
    limit = plan["early_a"] if d["ns"] <= 225600 else plan["max_displacement_a"]
    require(
        np.all(i >= 0)
        and np.all(i <= plan["max_a"])
        and (i[0] > 0) == (d["ns"] > 225600)
        and min(i[2:]) > 0,
        "current",
    )
    require(d["distance_a"] <= limit, "support")
    require(
        np.max(abs(H - H.T)) <= 1e-11
        and np.linalg.eigvalsh(H).min() > 1e-6
        and np.linalg.eigvalsh(d["conducting"]).min() > 1e-6
        and min(d["pivots"]) > 1e-6,
        "response",
    )


def pulse(ns, lib, model, plan, check):
    first, duty, z = seed(ns, lib)
    i = np.array(first["amps"])
    flux = np.array(first["flux"])
    torque = first["nm"]
    s = model.state(first["tick"], i)
    require(
        max(abs(flux - s["psi"])) <= 1e-12 and abs(s["nm"] - torque) < 1e-8, "restart"
    )
    initial = i @ flux - s["joule"]
    u, z, adc = command(START * 1e-9, i, z, CFG)
    sample = {
        "ns": START,
        "amps": i,
        "adc": adc,
        "request": u,
        "integrator": z,
        "due": STOP,
    }
    dt = ns * 1e-9
    rows = []
    edges = []
    incoming = returned = work = converted = loss = 0.0
    square = np.zeros(4)
    peak = i.copy()
    for instant in range(START, STOP, ns):
        if instant % 5000 == 0:
            check()
        g, v = step(lib, instant * 1e-9, duty)
        if not edges or g.tolist() != edges[-1]["gates"]:
            edges.append({"ns": instant, "gates": g.tolist(), "v": v})
        require(
            np.array_equal(v, 295 * ((g == 3).astype(float) - (g == 0)) - 2),
            "candidate",
        )
        end = instant + ns
        tick = end * 1e-9 * RATE
        t = tick * STEP
        require(model.x[0] <= t <= model.x[-1], "angle")
        H = model.H(t)
        b = model.p(t) - H @ model.u(t)
        M = H + np.eye(4) * R * dt / 2
        target = flux + dt * (v - R * i / 2) - b
        diag = {
            "ns": end,
            "tick": tick,
            "matrix": H,
            "target": target,
            "prior_flux": flux,
            "prior_amps": i,
            "requested": duty,
            "gates": g,
            "candidate_v": v,
        }
        try:
            x, res, active = currents(M, target)
            mask = np.ix_(active, active)
            diag.update(
                amps=x,
                flux=H @ x + b,
                conducting=H[mask],
                pivots=np.diag(np.linalg.cholesky(M[mask])) ** 2,
                residual=res,
                distance_a=np.linalg.norm(x - model.u(t)),
            )
            validate(diag, plan)
            s = model.state(tick, x)
            require(max(abs(s["psi"] - diag["flux"])) < 1e-12, "inversion")
        except (ValueError, np.linalg.LinAlgError):
            persist(OUT / "rejected.json", diag)
            raise
        mean = (i + x) / 2
        incoming += dt * 295 * mean[g == 3].sum()
        returned += dt * 295 * mean[g == 0].sum()
        loss += dt * 2 * mean.sum()
        work += dt * mean @ v
        square += dt * (i * i + i * x + x * x) / 3
        peak = np.maximum(peak, x)
        converted += dt * (torque + s["nm"]) * 18961.8 * np.pi / 60
        torque = s["nm"]
        rows.append({**diag, "nm": torque})
        i, flux = x, s["psi"]
    change = i @ flux - s["joule"] - initial
    cu = R * square.sum()
    duration = (STOP - START) * 1e-9
    balance = (work - cu - change - converted) / duration
    require(
        abs(balance) <= 5 and abs(incoming - returned - work - loss) < 1e-10, "closure"
    )
    require(
        [e["gates"] for e in edges]
        == [[0, 0, 3, 3], [0, 0, 0, 3], [3, 0, 0, 3], [3, 0, 0, 1], [3, 0, 0, 3]],
        "sequence",
    )
    err = np.array([e["ns"] for e in edges]) - timing(duty)
    require(np.min(err) >= -1e-6 and np.max(err) <= ns, "PWM")
    far = max(rows, key=lambda r: r["distance_a"])
    return {
        "ns": ns,
        "edges": edges,
        "timing_ns": err,
        "samples": [sample],
        "peak_a": peak,
        "rms_a": np.sqrt(square / duration),
        "incoming_j": incoming,
        "return_j": returned,
        "device_j": loss,
        "heat_j": cu,
        "terminal_j": work,
        "change_j": change,
        "converted_j": converted,
        "balance_w": balance,
        "max_distance_a": far["distance_a"],
        "furthest_ns": far["ns"],
        "snapshots": [
            {
                k: r[k]
                for k in ("ns", "amps", "flux", "nm", "gates", "distance_a", "tick")
            }
            for r in rows
            if r["ns"] % 1000 == 0 or r is far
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
            "revision": "M01-r30",
            "plan": sha(HERE / "plan.json"),
            "root": str(OUT),
        },
        "authorization",
    )
    start = time.monotonic()
    status = OUT / "receipt.json"
    with resources(OUT) as monitor, contextlib.ExitStack() as stack:
        prior = [ROOT / f"runs/m01-r{j}" for j in range(5, 30)]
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
            evidence = list(checks())
            require(
                len(evidence) == 9 and all(c["verdict"] == "pass" for c in evidence),
                "holdouts",
            )
            model = build()
            require(min(model.bound()) > 1, "matrix bound")
            lib = bridge(OUT)
            for ns in plan["steps_ns"]:
                check()
                receipt["attempts"].append(ns)
                persist(status, receipt)
                result, trace = pulse(ns, lib, model, plan, check)
                persist(OUT / f"trace-{ns}.json", trace)
                persist(OUT / f"result-{ns}.json", result)
            receipt["stop"] = "275 us limit"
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
