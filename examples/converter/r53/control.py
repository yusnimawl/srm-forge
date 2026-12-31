"""Command-only screens. Never advance a magnetic model or a motor current."""

import ctypes
import itertools
import subprocess
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from ..r14.bridge import SIL
from ..r48.plan import BASE, START, read, require
from ..r49.report import save

CFG = read(BASE / "m01/manifest.json")
BR = CFG["bridge"]
CTRL = CFG["control"]
RPM = CFG["config"]["rpm"]


@dataclass(frozen=True)
class Case:
    pwm: int = 20000
    adc: int = 20000
    ctrl: int = 20000
    delay: int = 50000
    counts: int = 4096
    event: bool = False
    single: bool = False
    propagation: bool = True
    freeze: bool = True
    adc_phase: int = 25000
    ctrl_phase: int = 25000
    kp: float = BR["kp_v_a"]
    ki: float = BR["ki_v_as"]
    quantum: float = BR["adc_max_a"] / 4095
    on: float = CTRL["on_deg"]
    off: float = CTRL["off_deg"]
    advance: float = 0.0
    rpm: float = RPM
    limit: float = CTRL["cap_a"]
    drops: bool = True
    comparator: bool = False

    def vector(self, step):
        require(
            step in [50, 100]
            and all(
                f in (20000, 40000, 80000, 100000) and 10**9 % (f * step) == 0
                for f in (self.pwm, self.adc, self.ctrl)
            ),
            "clock",
        )
        require(
            all(
                n >= 0 and n % step == 0
                for n in (self.delay, self.ctrl_phase, self.adc_phase)
            )
            and self.rpm == RPM
            and self.limit == CTRL["cap_a"]
            and 0 <= self.on < self.off < 60
            and self.quantum > 0
            and (
                not self.event
                or (self.single and self.delay == 0 and self.counts in (0, 4096))
            ),
            "controller",
        )
        return np.array(list(asdict(self).values()), float)


def cases():
    base = Case()
    yield "frozen", base
    for label, changes in [
        ("instant", {"delay": 0}),
        ("delay_5us", {"delay": 5000}),
        ("delay_25us", {"delay": 25000}),
        ("perfect_encoder", {"counts": 0}),
        ("encoder_1024", {"counts": 1024}),
        ("encoder_16384", {"counts": 16384}),
        ("adc_quarter", {"adc_phase": 12500}),
        ("adc_valley", {"adc_phase": 0}),
        ("sample_valley", {"adc_phase": 0, "ctrl_phase": 0}),
        ("no_drops", {"drops": False}),
        ("no_propagation", {"propagation": False}),
        ("ideal_bridge", {"drops": False, "propagation": False}),
        ("half_kp", {"kp": base.kp / 2}),
        ("double_kp", {"kp": base.kp * 2}),
        ("quad_kp", {"kp": base.kp * 4}),
        ("no_i", {"ki": 0}),
        ("quad_ki", {"ki": 4 * base.ki}),
        ("no_freeze", {"freeze": False}),
        ("early_on", {"on": base.on - 8.545}),
        ("early_off", {"off": base.off - 8.545}),
        ("early_both", {"on": base.on - 8.545, "off": base.off - 8.545}),
        ("lead_latch", {"advance": RPM * 6 * 50e-6}),
        ("predict", {"advance": RPM * 6 * 75e-6}),
        ("predict_double_kp", {"advance": RPM * 6 * 75e-6, "kp": base.kp * 2}),
        ("single", {"single": True}),
        ("predict_single", {"advance": RPM * 6 * 75e-6, "single": True}),
        ("event_single", {"single": True, "event": True, "delay": 0, "counts": 0}),
        (
            "event_ideal",
            {
                "single": True,
                "event": True,
                "delay": 0,
                "counts": 0,
                "propagation": False,
                "drops": False,
            },
        ),
    ]:
        yield label, replace(base, **changes)
    # Encoder compare using a 20 kHz supervisor, independent hardware edges.
    event = replace(base, single=True, event=True, delay=0)
    yield "counted_single", event
    event = replace(
        event,
        on=event.on - 180 / 4096 - RPM * 6 * 600e-9,
        off=event.off - 180 / 4096 - RPM * 6 * 200e-9,
    )
    yield "compare_single", event
    yield "compare_clamp", replace(event, comparator=True)
    yield "instant_single", replace(base, single=True, delay=0)
    for f in [40000, 80000, 100000]:
        for key in ["pwm", "adc", "ctrl"]:
            yield f"{key}_{f}", replace(base, **{key: f})
        # One full period of pipeline latency. All phases expressed in ns.
        p = 10**9 // f
        x = replace(
            base, pwm=f, adc=f, ctrl=f, delay=p, adc_phase=p // 2, ctrl_phase=p // 2
        )
        yield f"sync_{f}", x
        yield f"predict_{f}", replace(x, advance=RPM * 6 * 1.5 * p * 1e-9)
        yield (
            f"predict_single_{f}",
            replace(x, advance=RPM * 6 * 1.5 * p * 1e-9, single=True),
        )
    for delay, single, predict, physical in itertools.product([0, 1], repeat=4):
        yield (
            f"factor_{delay}{single}{predict}{physical}",
            replace(
                base,
                delay=delay * 50000,
                single=bool(single),
                advance=predict * RPM * 6 * 75e-6,
                propagation=bool(physical),
                drops=bool(physical),
            ),
        )


def compile_bridge(folder):
    so = folder / "screen.so"
    subprocess.run(
        [
            "gcc",
            "-std=c11",
            "-O3",
            "-ffp-contract=off",
            "-shared",
            "-fPIC",
            "-Wl,--gc-sections",
            "-ffunction-sections",
            "-fvisibility=hidden",
            "-I",
            SIL / "sim",
            "-I",
            SIL / "plant",
            Path(__file__).with_name("frozen.c"),
            SIL / "sim/srm_converter.c",
            SIL / "plant/srm_plant.c",
            "-lm",
            "-o",
            so,
        ],
        check=True,
    )
    f = ctypes.CDLL(str(so)).replay
    ptr = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    f.argtypes = (
        [ctypes.c_int] * 3
        + [ptr] * 3
        + [np.ctypeslib.ndpointer(dtype=np.uint8, flags="C_CONTIGUOUS"), ptr]
    )
    f.restype = None
    return f


def gates(lib, c, i, step):
    prefix = read(BASE / f"m01-r40/result-{step}.json")
    s = prefix["samples"][-1]
    initial = np.array(
        [*s["integrator"], *s["request"], *prefix["snapshots"][-1]["gates"]], float
    )
    require(
        i.ndim == 2
        and i.shape[1] == 4
        and np.min(i) >= 0
        and np.max(i) <= BR["adc_max_a"]
        and len(i) * step < 40_000_000,
        "samples",
    )
    gate = np.empty(i.shape, dtype=np.uint8)
    commands = np.full(i.shape, np.nan)
    lib(
        len(i),
        step,
        START,
        np.ascontiguousarray(i),
        c.vector(step),
        initial,
        gate,
        commands,
    )
    return gate, commands


if __name__ == "__main__":
    save(
        Path(__file__).with_name("cases.csv"),
        [{"name": k, **asdict(c)} for k, c in cases()],
    )
