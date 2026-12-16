"""Stack-length solve: the shortest stack whose winding scan still meets a worst-ratio target."""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from srmcore.model.design import RadialSRMParams

from .requirements import Requirements
from .sizing.stage1 import BOUND_SHARE, Stage1

# Loss torque cuts the rated shaft torque 10.1 to 11.8 % on the 8/6 screening case (docs/bike-v1-gates-results.md), rounded up.
RATED_ALLOWANCE = 0.12
# Stop when the bracket is this fraction of the meeting stack.
STACK_TOL_REL = 0.02
MAX_STACK_SCANS = 6
# Worst ratio grows as stack^e; the probe read 0.82, rounded down so the first guess lands just short.
STACK_EXPONENT0 = 0.8
_E_MIN, _E_MAX = 0.2, 2.0


def at_stack(machine: RadialSRMParams, stack_m: float) -> RadialSRMParams:
    return machine.model_copy(update={"stack_length": stack_m})


def lower_stack(machine: RadialSRMParams, stage: Stage1, req: Requirements, target: float) -> float:
    """No shorter stack can meet the target: the optimistic torque bound is linear in the stack."""
    return min(machine.stack_length, machine.stack_length * target * req.peak_torque_nm / stage.torque_upper)


def stack_estimate(machine: RadialSRMParams, stage: Stage1, req: Requirements, target: float) -> float:
    """Expected solved stack: the lower bound divided by the measured share of the bound, within [lower, top]."""
    lo = lower_stack(machine, stage, req, target)
    return min(machine.stack_length, max(lo, lo / BOUND_SHARE))


@dataclass(frozen=True)
class StackSolve:
    stack_m: float
    worst: float
    reached: bool
    target: float
    scans: tuple[tuple[float, float], ...]  # (stack, worst) in scan order

    @property
    def note(self) -> str:
        if self.reached:
            return f"stack solved: {self.stack_m*1e3:.1f} mm for worst ratio {self.target:.3f} ({len(self.scans)} scans)"
        return (f"stack target {self.target:.3f} not reached at the top stack (length or bending limit): "
                f"worst ratio {self.worst:.3f} at {self.stack_m*1e3:.1f} mm")


def solve_stack(worst: Callable[[float], float], lo: float, hi: float, target: float, *,
                rel_tol: float = STACK_TOL_REL, max_scans: int = MAX_STACK_SCANS) -> StackSolve:
    """Log-secant on worst = c stack^e; returns the shortest scanned stack that meets the target (`hi` if none does)."""
    b, wb = hi, worst(hi)
    scans = [(b, wb)]
    if not wb >= target:  # NaN counts as a miss
        return StackSolve(b, wb, False, target, tuple(scans))
    a = None  # longest scanned stack that misses
    while len(scans) < max_scans and b > lo and (a is None or b - a > rel_tol * b):
        e = STACK_EXPONENT0
        if len(scans) > 1 and scans[-1][0] != scans[-2][0] and all(math.isfinite(w) and w > 0 for _, w in scans[-2:]):
            e = math.log(scans[-1][1] / scans[-2][1]) / math.log(scans[-1][0] / scans[-2][0])
            e = min(max(e, _E_MIN), _E_MAX)
        s, w = scans[-1]
        if not (math.isfinite(w) and w > 0):  # no usable secant: bisect (a miss exists, since `hi` met the target)
            g = 0.5 * ((lo if a is None else a) + b)
        else:
            g = s * (target / w) ** (1 / e)
        if a is None:
            g = max(g, lo)
            if g >= b:
                g = 0.5 * (lo + b)
        else:
            g = min(max(g, a + 0.1 * (b - a)), b - 0.1 * (b - a))
        gw = worst(g)
        scans.append((g, gw))
        if gw >= target:
            b, wb = g, gw
        else:
            a = g
    return StackSolve(b, wb, True, target, tuple(scans))
