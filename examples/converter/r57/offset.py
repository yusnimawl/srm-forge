"""Exercise the production bridge at four carrier phases with identical absolute commands."""

import ctypes as c
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ..r14.bridge import SIL
from ..r48.plan import require
from ..r54.replay import CASE, recorded


def compile_offsets(folder):
    binary = folder / "phase.so"
    subprocess.run(
        [
            "gcc",
            "-O3",
            "-shared",
            "-fPIC",
            "-fvisibility=hidden",
            "-ffunction-sections",
            "-Wl,--gc-sections",
            "-I",
            SIL / "sim",
            "-I",
            SIL / "plant",
            Path(__file__).with_suffix(".c"),
            SIL / "sim/srm_converter.c",
            SIL / "plant/srm_plant.c",
            "-lm",
            "-o",
            binary,
        ],
        check=True,
    )
    fn = c.CDLL(str(binary)).shift
    array = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    fn.argtypes = [
        c.c_int,
        c.c_int,
        c.c_int,
        array,
        np.ctypeslib.ndpointer(dtype=np.uint8, flags="C_CONTIGUOUS"),
        array,
    ]
    fn.restype = None
    return fn


def check_driver(shift, dt, duty, expected, voltage):
    require(
        dt in (50, 100)
        and duty.shape == expected.shape == voltage.shape
        and duty.ndim == 2
        and duty.shape[1] == 4
        and np.isin(duty, [-1.0, 0.0, 1.0]).all(),
        "event architecture",
    )
    rows = []
    for offset in (0, 12500, 25000, 37500):
        gates = np.empty(duty.shape, np.uint8)
        v = np.empty(duty.shape)
        shift(len(gates), dt, offset, np.ascontiguousarray(duty, dtype=float), gates, v)
        mismatch = np.count_nonzero(gates != expected)
        require(mismatch == 0 and np.array_equal(v, voltage), "carrier sensitivity")
        rows.append(
            {
                "step_ns": dt,
                "offset_ns": offset,
                "phase_steps": gates.size,
                "unequal": mismatch,
                "max_voltage_delta": np.max(abs(v - voltage)),
            }
        )
    return rows


def check(trace, dt):
    from ..r53.control import compile_bridge

    with TemporaryDirectory() as tmp:
        lib = compile_bridge(Path(tmp))
        require(
            CASE.event
            and CASE.single
            and CASE.comparator
            and np.array_equal(recorded(lib, dt, trace["prior_amps"]), trace["gates"]),
            "controller replay",
        )
        return check_driver(
            compile_offsets(Path(tmp)),
            dt,
            trace["duty"],
            trace["gates"],
            trace["voltage"],
        )
