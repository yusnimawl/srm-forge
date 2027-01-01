"""Fit encoder freewheel intervals to the archived voltage deficit, without a current surrogate."""

import ctypes
import itertools
import subprocess
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ..r54 import replay
from ..r57.offset import compile_offsets
from .plan import CACHE, OUT, REF, RPM, persist, read, require, sha

TICK = 60 / 2048  # One third of an encoder count. Phase offsets are exactly 512 units.
RISE, FALL = RPM * 6 * np.array([600, 200]) * 1e-9
FILE = OUT / "pulse.json"


def edge(angle, lag):
    # Over six pitches the next encoder count is 0, 1 or 2 units away.
    return round((angle - lag) / TICK) - 1


def design():
    with np.load(REF / "dense.npz") as f:
        v = f["applied_v_720"]
    on, off = 220 / 12, 608 / 12
    a, b = edge(on, RISE), edge(off, FALL)
    actual = (b - a) * TICK + FALL - RISE
    out = []
    for p, splits in enumerate(
        ((220, 552, 608), (220, 608), (220, 608), (220, 480, 608))
    ):
        values = np.roll(v[:, p], -180 * p)
        # Both energized and returning rails lose 2 V. Match the whole-cycle
        # integral for continuous conduction, using it as a target for C/D too.
        removed = (295 - values[220:608]) / 295
        require(removed.min() > -1e-9 and removed.max() <= 2, "deficit")
        width = removed.sum() / 12
        target = width - 120 / 295 + 2 * (actual - (off - on))
        intervals = []
        for left, right in itertools.pairwise(splits):
            w = removed[left - 220 : right - 220]
            center = np.average((np.arange(left, right) + 0.5) / 12, weights=w)
            span = target * w.sum() / removed.sum()
            lo, hi = edge(center - span / 2, FALL), edge(center + span / 2, RISE)
            require(
                a + 6 < lo < hi < b - 6
                and (not intervals or lo > intervals[-1][1] + 6),
                "order",
            )
            intervals.append([lo, hi])
        delivered = sum((hi - lo) * TICK + RISE - FALL for lo, hi in intervals)
        out.append(
            {
                "phase": "ABCD"[p],
                "ideal_removed_deg": width,
                "target_deg": target,
                "achieved_deg": delivered,
                "freewheel": intervals,
            }
        )
    return {"on": a, "off": b, "phases": out}


def register():
    failed = CACHE / "drive-00"
    reject = read(failed / "rejected-100.json")
    require(not FILE.exists() and reject["state"]["distance"] > 1.27, "rejection")
    persist(
        OUT / "rejected.json", dict(receipt=read(failed / "receipt.json"), **reject)
    )
    persist(
        FILE,
        {
            "schedule": design(),
            "source": sha(Path(__file__)),
            "c": sha(Path(__file__).with_suffix(".c")),
            "parent": sha(OUT / "plan.json"),
            "rejection": sha(OUT / "rejected.json"),
        },
    )


def implementation():
    return {
        "original": sha(FILE),
        "source": sha(Path(__file__)),
        "c": sha(Path(__file__).with_suffix(".c")),
    }


CHANGE = 25_625_000
TRIM = OUT / "trim.json"


def thresholds():
    conf = read(FILE)
    x = conf["schedule"]
    require(
        read(TRIM)["implementation"] == implementation()
        and read(TRIM)["change_ns"] == CHANGE
        and conf["parent"] == sha(OUT / "plan.json"),
        "pulse identity",
    )
    base = np.array(
        [
            [
                x["on"],
                x["off"],
                *np.ravel(p["freewheel"]),
                *([-1, -1] if len(p["freewheel"]) == 1 else []),
            ]
            for p in x["phases"]
        ],
        dtype=np.int32,
    )

    second = base.copy()
    second[2, 3] += 6
    second[3, 3] += 12
    second[3, 4] -= 9
    return np.stack((base, second))


def compile_control(folder):
    so = folder / "encoder.so"
    subprocess.run(
        ["gcc", "-O3", "-fPIC", "-shared", Path(__file__).with_suffix(".c"), "-o", so],
        check=True,
    )
    f = ctypes.CDLL(str(so)).schedule
    ptr = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    f.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS"),
        ptr,
        ptr,
    ]
    f.restype = None
    return f, compile_offsets(folder), thresholds()


def recorded(lib, dt, i):
    f, driver, table = lib
    duty = np.empty(i.shape)
    g = np.empty(i.shape, np.uint8)
    f(len(i), dt, table, np.ascontiguousarray(i), duty)
    driver(len(i), dt, 0, duty, g, np.empty_like(duty))
    return g


def requested(ns, table):
    counts = np.floor(ns * 1e-9 * RPM / 60 * 4096)
    u = (3 * counts[:, None] - 512 * np.arange(4)) % 2048
    at = np.searchsorted(ns, CHANGE)
    return np.concatenate([schedule(u[:at], table[0]), schedule(u[at:], table[1])])


def schedule(u, table):
    a, b, c, d, e, f = table.T
    hold = ((u >= c) & (u < d)) | ((u >= e) & (u < f))
    return np.where((u >= a) & (u < b), np.where(hold, 0.0, 1.0), -1.0)


class Comparator:
    """Scheduled freewheel and latched current protection are independent."""

    def __init__(self):
        self.trip = np.zeros(4, bool)

    def __call__(self, plan, i, prior):
        self.trip = (plan >= 0) & ((i >= 150 - 1e-10) | (self.trip & (i > 149)))
        return np.where((plan == 1) & self.trip, 0.0, plan)


def expected(dt, duty, current):
    # A trip requires new placement and an independent event bracket.
    require(
        np.max(current) < 150 - 1e-10
        and np.array_equal(duty, requested(np.arange(len(duty)) * dt, thresholds())),
        "unscheduled comparator action",
    )
    prior = np.vstack((-np.ones(4), duty[:-1]))
    edges = []
    for n, k in zip(*np.nonzero(duty != prior), strict=True):
        lag = 600 if duty[n, k] > prior[n, k] else 200
        t = np.floor(n * dt / replay.COUNT_NS) * replay.COUNT_NS
        require((n - 1) * dt - 1e-5 <= t <= n * dt + 1e-5, "edge bracket")
        if n * dt + lag < len(duty) * dt:
            edges.append([float(t + lag), int(k), int([1, 3, 0][int(duty[n, k])])])
    return sorted(edges)


def crossing(gates, a, b, start, end):
    require(max(b) < 150, "field guide reaches trip")
    return end, None


@contextmanager
def active():
    table = thresholds()
    with (
        patch.object(replay, "command", Comparator()),
        patch.object(replay, "recorded", recorded),
        patch.object(replay, "expected", expected),
        patch.object(replay, "enabled", lambda ns: requested(ns, table)),
    ):
        yield


if __name__ == "__main__":
    register()
