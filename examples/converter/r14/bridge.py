"""Fixed-command bridge and diode complementarity at first actuation."""

import ctypes as c
import subprocess
from pathlib import Path

import numpy as np

from ..r5.plan import require

HERE = Path(__file__).parent
SIL = HERE.parents[2] / "src/srmsil/c"


def bridge(folder):
    binary = folder / "start.so"
    subprocess.run(
        [
            "gcc",
            "-O3",
            "-fPIC",
            "-shared",
            "-Wl,--gc-sections",
            "-ffunction-sections",
            "-fvisibility=hidden",
            "-I",
            SIL / "sim",
            "-I",
            SIL / "plant",
            HERE / "gates.c",
            SIL / "sim/srm_converter.c",
            SIL / "plant/srm_plant.c",
            "-lm",
            "-o",
            binary,
        ],
        check=True,
    )
    lib = c.CDLL(str(binary))
    lib.init.argtypes = [c.c_double, c.c_int]
    lib.init.restype = None
    lib.advance.argtypes = [c.c_int, c.c_int, c.c_double, c.c_double]
    lib.candidate.restype = c.c_double
    return lib


def step(lib, t, duty):
    for j, u in enumerate(duty):
        lib.advance(j, 0 if u < 0 else -1, float(u), t)
    return np.array([lib.gates(j) for j in range(4)]), np.array(
        [lib.candidate(j) for j in range(4)]
    )


def currents(H, target):
    """Enumerate active sets in descending order. Only the valid solution conducts."""
    for mask in range(15, -1, -1):
        active = np.array([bool(mask & (1 << j)) for j in range(4)])
        h = H[np.ix_(active, active)]
        x = np.zeros(4)
        if mask:
            x[active] = np.linalg.solve(h, target[active])
        if np.any(x[active] <= 0):
            continue
        r = H @ x - target
        if np.all(r[~active] >= -1e-13) and abs(r[active]).max(initial=0) < 1e-12:
            return x, r, active
    raise ValueError("no admissible diode state")


def command(t, i, integrator, config):
    cfg, ctrl, b = config["config"], config["control"], config["bridge"]
    counts = cfg["encoder_counts"]
    turns = np.floor(t * cfg["rpm"] / 60 * counts) / counts
    theta = (6 * turns - np.arange(4) / 4) % 1 * 60
    on = (theta >= ctrl["on_deg"]) & (theta < ctrl["off_deg"])
    q = b["adc_max_a"] / (2 ** cfg["adc_bits"] - 1)
    require(np.all((i >= 0) & (i <= b["adc_max_a"])), "ADC range")
    samples = q * np.floor(i / q + 0.5)
    e = ctrl["cap_a"] - samples
    p = b["kp_v_a"] * e
    v = p + integrator
    freeze = ((v >= 295) & (e > 0)) | ((v <= 0) & (e < 0))
    z = np.where(
        on,
        np.clip(integrator + np.where(freeze, 0, b["ki_v_as"] * e / 20000), 0, 295),
        0,
    )
    return np.where(on, np.clip((p + z) / 295, 0, 1), -1), z, samples
