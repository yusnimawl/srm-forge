"""Run the unchanged production bridge at the receiving speed and archive only new rows."""

import contextlib
import os
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r4 import checks
from ..r48 import refine, replay, windows
from ..r48 import run as cells
from ..r48.plan import digest
from ..r53.control import Case
from ..r54 import pilot as old
from ..r54 import replay as control
from ..r55.run import cached, pair
from ..r56 import run as prior
from ..r57.run import sampler
from ..r60.edges import checked
from . import pulse
from .guard import run_guarded
from .plan import (
    CACHE,
    OMEGA,
    OUT,
    PITCH,
    PLAN,
    R63,
    ROOT,
    RPM,
    audit,
    persist,
    read,
    require,
    sha,
)

CFG = read(OUT / "plan.json")
STEPS = (100, 50)
RATE = OMEGA / refine.STEP


class Receiving(Case):
    def vector(self, step):
        require(asdict(self) == CFG["control"] and step in STEPS, "registered control")
        v = R63.vector(step)
        v[14:16] = self.on, self.off
        v[17] = RPM
        require(
            np.array_equal(v, np.array(list(asdict(self).values()), float)),
            "control ABI",
        )
        return v


CASE = Receiving(**CFG["control"])


@contextlib.contextmanager
def speed():
    with (
        patch.object(old, "CASE", CASE),
        patch.object(control, "CASE", CASE),
        patch.object(control, "COUNT_NS", 60e9 / (RPM * 4096)),
        patch.object(replay, "RATE", RATE),
        patch.object(refine, "RATE", RATE),
        patch.object(old.startup, "RATE", RATE),
        patch.object(windows, "OMEGA", OMEGA),
        patch.object(checks, "OMEGA", OMEGA),
        checked(),
    ):
        yield


def end(j):
    t = int(np.ceil(j * PITCH / 100)) * 100
    while refine.coordinate(t) / refine.STEP * refine.STEP != refine.coordinate(t):
        t += 100
    return t


def verify():
    require(
        sha(OUT / "reference.json") == CFG["reference"]
        and digest(audit()) == digest(read(OUT / "reference.json"))
        and sha(OUT / "candidates.csv") == CFG["candidates"]
        and sha(Path(__file__).with_name("plan.py")) == CFG["plan_code"]
        and version("cvxopt") == PLAN["cholesky"]["cvxopt"]
        and old.provenance()["versions"] == PLAN["versions"]
        and all(sha(ROOT / k) == h for k, h in PLAN["sources"].items())
        and CASE.rpm == RPM
        and CASE.limit == 150
        and CASE.pwm == CASE.ctrl == CASE.adc == 20000,
        "case",
    )


def save_chunk(folder, t, dt, first, summary):
    data = {
        k: v if k in {"expected", "prior_gates"} else v[first:] for k, v in t.items()
    }
    path = folder / f"{dt}.npz"
    if not path.exists():
        tmp = path.with_suffix(".npz.tmp")
        with tmp.open("wb") as f:
            np.savez(f, **data)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    with np.load(path) as z:
        require(
            set(z.files) == set(data)
            and all(np.array_equal(z[k], v) for k, v in data.items()),
            "chunk",
        )
    return {"sha": sha(path), "summary": summary}


def load_chunk(folder, dt, prev, meta):
    path = folder / f"{dt}.npz"
    require(
        sha(path) == meta["sha"] and all(meta["summary"]["checks"].values()),
        "chunk identity",
    )
    with np.load(path) as z:
        return {
            k: z[k]
            if prev is None or k in {"expected", "prior_gates"}
            else np.concatenate((prev[k], z[k]))
            for k in z.files
        }


def block(session, folder, stop, m, traces, ctx, guide, lib, ref, kernel, native):
    folder.mkdir(exist_ok=True)
    checkpoint = folder / "completed.json"

    def check():
        require(
            not (session / "pause").exists()
            and len(list(folder.rglob("*.spent"))) < PLAN["max_attempts"],
            "pause or cap",
        )

    with (
        patch.object(old.Symmetric, "residual", old.optimized(native)),
        old.variant("fused", kernel),
        patch.object(old, "sample", sampler(ctx)),
        patch.object(old, "crossing", pulse.crossing),
    ):
        if checkpoint.exists():
            with patch.object(old, "cell", cached), patch.object(cells, "cell", cached):
                m = old.build(ctx, folder, m, traces[50], guide, stop, check)
        else:
            m = old.build(ctx, folder, m, traces[50], guide, stop, check)
    rows = {}
    for dt in STEPS:
        prev = traces[dt]
        if checkpoint.exists():
            meta = read(checkpoint)
            require(
                meta["stop"] == stop and meta["plan"] == sha(pulse.FILE),
                "clock/plan",
            )
            traces[dt] = load_chunk(folder, dt, prev, meta[str(dt)])
        else:
            t, s = prior.replay(session, m, dt, lib, ref, traces, stop)
            rows[str(dt)] = save_chunk(
                folder, t, dt, 0 if prev is None else len(prev["ns"]), s
            )
            traces[dt] = t
        require(traces[dt]["ns"][-1] == stop, "end time")
    if rows:
        persist(checkpoint, {**rows, "plan": sha(pulse.FILE), "stop": stop})
    return m


def work(session, start, stop):
    verify()
    lib = old.bridge(session)
    ref = pulse.compile_control(session)
    kernel = old.compile_kernel(session)
    native = old.compile_residual(session)
    ctx = old.setup(PLAN)
    traces = dict.fromkeys(STEPS)
    m = None
    with speed(), pulse.active():
        guide = control.recorded(ref, 50, np.zeros((end(stop) // 50, 4)))
        results = []
        for j in range(2, stop + 1, 2):
            folder = CACHE / f"shaped-{j:03}"
            require(j > start or (folder / "completed.json").exists(), "history")
            m = block(
                session, folder, end(j), m, traces, ctx, guide, lib, ref, kernel, native
            )
            if j <= start:
                continue
            w = pair(traces, (j - 2) * PITCH, j * PITCH)
            results.append({"pitch": j, **w})
            persist(session / "windows.json", results)
            print(
                j,
                w["fine"]["powers_w"]["converted_torque"],
                max(w["fine"]["phase"]["peak_a"]),
                w["difference"],
                flush=True,
            )
            require(prior.within(w["difference"]), "grid difference")
            for k in ("fine", "coarse"):
                z = w[k]
                require(
                    max(z["phase"]["peak_a"]) <= 170
                    and max(z["phase"]["rms_a"]) <= 20 * 6.021984195992642
                    and all(max(z["devices"][p]["rms_a"]) <= 100 for p in "UL"),
                    "current review",
                )


if __name__ == "__main__":
    a = read(Path(os.environ["M02_HOLD"]))
    start, stop = a["args"]
    require(
        a["label"].startswith("drive-")
        and 0 <= start < stop <= 210
        and start % 2 == stop % 2 == 0
        and stop - start <= 14
        and (start >= 6 or (stop <= 6 and a["spent"] + a["budget"] <= 3900)),
        "range",
    )
    run_guarded(a["label"], a["budget"], work, start, stop)
