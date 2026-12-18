"""Stage-2 goal values of a cross-section's swept stacks: weight, torque at base speed, power at top speed and torque
ripple, with the mutual coupling between phases in the torque, power and ripple (generate spec section 7, magnetic
design plan builder's calls C1 and C3 to C7).

The goal points are those of spec 7.2: base speed with the required peak torque and top speed with the required peak
power. At each point the drive model's least-copper stroke is taken at EM torque = required x (1 + `RATED_ALLOWANCE`)
(the allowance stands in for the loss torque), first with no coupling (`drive.coupled.uncoupled_on_map`, no field
solve) and then, on the stacks chosen for it, with every phase solved at once (`drive.coupled.coupled_on_map`). The
coupling of a point is reported as (coupled - uncoupled) / uncoupled mean shaft torque; the envelope torque at base and
the envelope power at top are EM numbers, so they are scaled by the same change over the uncoupled EM torque (shaft
plus the loss torque), `em_coupling` (C4). Under `couple = "pareto"` only the stacks on the cross-section's Pareto set before
coupling get their own coupled strokes; the others carry the factor of the nearest coupled stack (C3).

With `GoalSettings.single_pulse` the uncoupled strokes are single pulses (no continuous conduction), so the coupled
check starts from a single pulse; the coupled passes are not restricted. Each goal point also reports the phase
overlap of its uncoupled stroke (`phases_on`), for the report only."""
from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from srmcore.maps.run import MapResult
from srmcore.maps.stroke import DEFAULT_STROKE_ANGLES, stroke_angles
from srmcore.mesh.settings import resolve_mesh_settings
from srmcore.model.design import Design, RadialSRMParams
from srmcore.model.errors import WorkerCrashed

from .drive.coupled import MAX_PASSES, PhaseSolve, UncoupledStroke, coupled_on_map, fe_solve, uncoupled_on_map, winding_map
from .pareto import pareto_mask
from .requirements import Requirements
from .stack import RATED_ALLOWANCE
from .turns import lowest_l_inc

if TYPE_CHECKING:
    from .evaluate import Evaluation

_NAN = float("nan")
POINTS = ("base", "top")

# coupled_solve(static, ref, w, machine) -> PhaseSolve; replaces `drive.coupled.fe_solve` (tests)
SolveFactory = Callable[..., PhaseSolve]

# Failures that are not the design's: they leave `stack_goals` instead of failing one goal point.
PASS_THROUGH = (InterruptedError, MemoryError, BrokenProcessPool, WorkerCrashed)

PHASES_ON_SHARE = 0.10   # a phase counts as on above this share of the winding current limit


class GoalSettings(BaseModel):
    """How a study computes the stage-2 goals: `stacks` swept stacks per cross-section (1: the solved stack only),
    `couple` which of them get their own coupled strokes ("pareto": those on the cross-section's Pareto set before
    coupling; "all": every EM-feasible stack), `max_passes` all-phase solves per coupled stroke and `n_angles` stroke
    angles over one rotor pole pitch. `single_pulse` makes every stroke the search chooses a single pulse: the
    winding scan, the envelope, the stack solve and sweep, and the uncoupled goal strokes (the evaluation reads it
    too). It is left out of the repr, so within one srmapp version a study without it hashes as it would without the
    field (`study.run_hash` adds it when it is set)."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    stacks: int = Field(5, ge=1, le=10)
    couple: Literal["pareto", "all"] = "pareto"
    max_passes: int = Field(MAX_PASSES, ge=1, le=16)
    n_angles: int = Field(DEFAULT_STROKE_ANGLES, ge=8, le=360)
    single_pulse: bool = Field(False, repr=False)


@dataclass(frozen=True)
class PointGoal:
    """One goal point of one stack: shaft torques in N·m, ripples (max - min) / mean of shaft torque.
    `coupling_rel` is the change of the mean shaft torque over the uncoupled one, `coupling_em_rel` the same change
    over the uncoupled EM torque (`em_coupling`). The coupled fields are NaN where the stack has no coupled stroke of
    its own."""
    name: str                      # "base" or "top"
    rpm: float
    required_nm: float
    torque_uncoupled_nm: float
    ripple_uncoupled: float
    torque_coupled_nm: float = _NAN
    ripple_coupled: float = _NAN
    coupling_rel: float = _NAN
    coupling_em_rel: float = _NAN
    passes: int = 0
    last_change: float = _NAN
    unsettled: bool = False
    error: str = ""                # the all-phase solve's failure, empty when it ran


@dataclass(frozen=True)
class Goals:
    """The goal values of one swept stack. `torque_base_nm` is the envelope torque at base speed and `power_top_w`
    the envelope power at top speed, each times 1 + its point's EM coupling (`PointGoal.coupling_em_rel`; the
    stack's own, or that of the stack `coupling_from` names); `coupling_rel_*` is the shaft-torque change shown
    beside them. `ripple` is the larger of `ripple_base` and `ripple_top` (coupled),
    `ripple_uncoupled` the larger of the uncoupled two. `coupling_spread` is the largest difference of the coupling
    factor (base or top) between the cross-section's own coupled stacks, None with fewer than two.
    `i_ripple_limited_a` is the winding current the ripple rule left and `l_inc_min_h` the lowest incremental
    inductance it used. `meets` is the hard minimum on the coupled numbers; `reason` names its first failure;
    `coupled_meets` is None where `meets` rests on uncoupled numbers only. `phases_on_base` and `phases_on_top` are
    the phase overlap of the uncoupled stroke at each goal point (`phases_on`; NaN without a stroke), a report only;
    `single_pulse` is the goal settings' rule the strokes were chosen under."""
    cross_section: str
    stack_index: int
    stack_m: float
    torque_base_nm: float = _NAN
    power_top_w: float = _NAN
    ripple_base: float = _NAN
    ripple_top: float = _NAN
    ripple: float = _NAN
    ripple_uncoupled_base: float = _NAN
    ripple_uncoupled_top: float = _NAN
    ripple_uncoupled: float = _NAN
    coupling_rel_base: float = _NAN
    coupling_rel_top: float = _NAN
    coupling_passes: int | None = None
    coupling_unsettled: bool = False
    coupling_from: str = ""        # "own", "s<k>" (carried from that stack) or "" (no coupled stroke)
    coupling_spread: float | None = None
    i_ripple_limited_a: float = _NAN
    l_inc_min_h: float = _NAN
    meets: bool = False
    reason: str = ""
    points: tuple[PointGoal, ...] = ()
    note: str = ""
    phases_on_base: float = _NAN
    phases_on_top: float = _NAN
    single_pulse: bool = False

    @property
    def coupled_meets(self) -> bool | None:
        """`meets` where it rests on coupled numbers (an own or carried coupled stroke) or on a goal point no stroke
        reaches; None where no stack of the cross-section has a coupled stroke, so the numbers are the uncoupled
        ones."""
        if self.coupling_from or self.reason.startswith("no stroke"):
            return self.meets
        return None


def goal_points(req: Requirements) -> tuple[tuple[str, float, float], ...]:
    """(name, rpm, required shaft torque) of the two goal points: base speed with the required peak torque, top
    speed with the required peak power."""
    return (("base", req.base_speed_rpm, req.peak_torque_nm),
            ("top", req.max_speed_rpm, req.peak_power_w / (req.max_speed_rpm * 2 * math.pi / 60)))


def goal_angles(design: Design, n: int = DEFAULT_STROKE_ANGLES) -> np.ndarray:
    """The stroke angles of `design` (one rotor pole pitch, snapped to its band pitch), as the all-phase solves take
    them, without building the mesh."""
    divisions = resolve_mesh_settings(design.machine, design.mesh).band_divisions
    return stroke_angles(SimpleNamespace(settings=SimpleNamespace(band_divisions=divisions)),
                         2 * math.pi / design.machine.n_rotor_poles, n)


def stack_values(stacks: Sequence[float], top: float, n: int) -> list[float]:
    """`n` stacks evenly from the first of `stacks` (the solved stack) to `top`; stacks within 1e-9 m of one another
    are one stack. Just the solved stack when `top` is not above it."""
    s0 = stacks[0]
    if n <= 1 or not top > s0 + 1e-9:
        return [s0]
    out: list[float] = []
    for s in np.linspace(s0, top, n):
        s = float(s)
        if not out or s - out[-1] > 1e-9:
            out.append(s)
    out[-1] = float(top)
    return out


def phases_on(stroke: UncoupledStroke, current_limit: float) -> float:
    """The mean over the stroke angles (one rotor pole pitch) of the number of phases whose current is above
    `PHASES_ON_SHARE` x `current_limit` (A), from the uncoupled stroke's phase currents."""
    return float(np.mean(np.sum(stroke.currents > PHASES_ON_SHARE * current_limit, axis=1)))


def em_coupling(coupled_nm: float, uncoupled_nm: float, loss_nm: float) -> float:
    """The coupled-minus-uncoupled mean shaft torque over the uncoupled EM torque (shaft plus `loss_nm`): the
    relative change of the EM torque, which scales the EM envelope. NaN when the uncoupled EM torque is not positive."""
    em = uncoupled_nm + loss_nm
    return (coupled_nm - uncoupled_nm) / em if em > 0 else _NAN


def _worst(x: float) -> float:
    return x if math.isfinite(x) else math.inf


def _base_index(env, req: Requirements) -> int:
    return int(np.argmin(np.abs(env.speeds_rpm - req.base_speed_rpm)))


def before_coupling_front(evals: Sequence[Evaluation], unc: Sequence[dict | None], req: Requirements) -> list[int]:
    """Indices of the stacks on the cross-section's Pareto set before coupling: EM-feasible stacks with both goal
    points, over mass (lower), envelope torque at base and envelope power at top (higher) and uncoupled ripple
    (lower)."""
    ok = [k for k, (e, u) in enumerate(zip(evals, unc)) if e.feasible and u is not None and e.envelope is not None]
    if not ok:
        return []
    values = np.array([[evals[k].mass_kg, evals[k].envelope.torque[_base_index(evals[k].envelope, req)],
                        evals[k].envelope.power[-1], max(_worst(unc[k][p].ripple) for p in POINTS)] for k in ok])
    values[~np.isfinite(values)] = np.inf
    keep = pareto_mask(values, (False, True, True, False))
    return [k for k, m in zip(ok, keep) if m]


def nearest(k: int, own: Sequence[int], stacks: Sequence[float]) -> int | None:
    """The own coupled stack nearest to stack `k` by length, the shorter on a tie."""
    if not own:
        return None
    return min(own, key=lambda j: (abs(stacks[j] - stacks[k]), stacks[j]))


def stack_goals(evals: Sequence[Evaluation], machines: Sequence[RadialSRMParams], results: Sequence[MapResult],
                raw: MapResult, ref: Design, req: Requirements, margin: float, settings: GoalSettings, *,
                cross_section: str, solver: str = "ngsolve", workers: int | None = None, cache_dir=None,
                cancel: Callable[[], bool] | None = None, coupled_solve: SolveFactory | None = None,
                allowance: float = RATED_ALLOWANCE) -> list[Goals]:
    """The goal values of each swept stack. `evals[k]` is the evaluation at stack k on the reference-turns machine
    `machines[k]` (`ref.machine` with another stack length) whose map is `results[k]` (restacked from `raw`, end
    winding included); `raw` is the 2D map of `ref`. The all-phase solves run on `ref` through `fe_solve` (the mesh
    of `ref` is built once, on the first coupled stroke) unless `coupled_solve` replaces it. The failures of
    `PASS_THROUGH` (a cancelled solve, memory, a broken pool) propagate, and so does any failure outside a coupled
    stroke (mesh or solver set-up, the uncoupled strokes); any other failure of a coupled stroke makes that point
    fail."""
    stacks = [m.stack_length for m in machines]
    points = goal_points(req)
    continuous = not settings.single_pulse
    angles = goal_angles(ref, settings.n_angles)
    static: list = []

    def solve_for(w, m):
        if coupled_solve is not None:
            return coupled_solve(None, ref, w, m)
        if not static:
            from srmcore.mesh import build_machine_mesh
            static.append(build_machine_mesh(ref))
        return fe_solve(static[0], ref, w, m, solver=solver, workers=workers, cache_dir=cache_dir, cancel=cancel)

    wmaps: list[MapResult | None] = []
    unc: list[dict[str, UncoupledStroke] | None] = []
    for e, m in zip(evals, machines):
        w = e.winding
        if e.status != "ok" or w is None or e.envelope is None:
            wmaps.append(None)
            unc.append(None)
            continue
        wm = winding_map(raw, ref, w, m)
        wmaps.append(wm)
        got = {name: uncoupled_on_map(wm, m, req.bus_voltage_v, w.resistance, w.current, rpm, t, angles,
                                      allowance=allowance, continuous=continuous) for name, rpm, t in points}
        unc.append(None if any(v is None for v in got.values()) else got)
    if settings.couple == "all":
        own = [k for k, (e, u) in enumerate(zip(evals, unc)) if e.feasible and u is not None]
    else:
        own = before_coupling_front(evals, unc, req)
    coupled: dict[int, dict[str, PointGoal]] = {}
    for k in own:
        w, m = evals[k].winding, machines[k]
        solve = solve_for(w, m)
        got = {}
        for name, rpm, t in points:
            u = unc[k][name]
            try:
                c = coupled_on_map(wmaps[k], m, req.bus_voltage_v, w.resistance, w.current, rpm, t, solve, angles,
                                   allowance=allowance, max_passes=settings.max_passes, continuous=continuous)
            except PASS_THROUGH:
                raise
            except Exception as exc:  # one failed solve must not lose the cross-section
                got[name] = PointGoal(name, rpm, t, u.torque_nm, u.ripple, unsettled=True,
                                      error=f"{type(exc).__name__}: {exc}")
                continue
            got[name] = PointGoal(name, rpm, t, c.torque_uncoupled_nm, c.ripple_uncoupled, c.torque_coupled_nm,
                                  c.ripple_coupled, c.coupling_rel,
                                  em_coupling(c.torque_coupled_nm, c.torque_uncoupled_nm, u.loss_torque_nm),
                                  c.passes, c.last_change, c.unsettled)
        coupled[k] = got
    rels = [[coupled[k][p].coupling_rel for k in own] for p in POINTS]
    spread = (max(float(np.nanmax(r) - np.nanmin(r)) if np.isfinite(r).any() else 0.0 for r in map(np.array, rels))
              if len(own) > 1 else None)
    out = []
    for k, (e, m) in enumerate(zip(evals, machines)):
        g = dict(cross_section=cross_section, stack_index=k, stack_m=m.stack_length, single_pulse=settings.single_pulse)
        if unc[k] is None and wmaps[k] is None:
            out.append(Goals(**g, reason="" if e.status != "ok" or e.winding is None else "no stroke"))
            continue
        w = e.winding
        g.update(i_ripple_limited_a=w.current, l_inc_min_h=lowest_l_inc(results[k], m, w, w.current),
                 coupling_spread=spread)
        if unc[k] is None:
            miss = next(name for name, rpm, t in points
                        if uncoupled_on_map(wmaps[k], m, req.bus_voltage_v, w.resistance, w.current, rpm, t, angles,
                                            allowance=allowance, continuous=continuous) is None)
            out.append(Goals(**g, reason=f"no stroke at {miss}"))
            continue
        u = unc[k]
        ur = {p: u[p].ripple for p in POINTS}
        g.update(phases_on_base=phases_on(u["base"], w.current), phases_on_top=phases_on(u["top"], w.current))
        note = ""
        if k in coupled:
            pts = coupled[k]
            rel = {p: pts[p].coupling_rel for p in POINTS}
            em = {p: pts[p].coupling_em_rel for p in POINTS}
            rip = {p: pts[p].ripple_coupled for p in POINTS}
            src, unsettled = "own", any(pts[p].unsettled for p in POINTS)
            passes = max(pts[p].passes for p in POINTS)
            bad = next((p for p in POINTS if pts[p].unsettled), None)
            why = "" if bad is None else (f"coupled solve failed at {bad}" if pts[bad].error else f"coupling unsettled at {bad}")
            points_out = tuple(pts[p] for p in POINTS)
        elif (j := nearest(k, own, stacks)) is not None:
            pts = coupled[j]
            rel = {p: pts[p].coupling_rel for p in POINTS}
            em = {p: pts[p].coupling_em_rel for p in POINTS}
            rip = {p: ur[p] + pts[p].ripple_coupled - pts[p].ripple_uncoupled for p in POINTS}
            src, unsettled, passes = f"s{j}", any(pts[p].unsettled for p in POINTS), None
            bad = next((p for p in POINTS if pts[p].unsettled), None)
            why = "" if bad is None else (f"coupled solve failed at s{j}" if pts[bad].error else f"coupling unsettled at s{j}")
            note = (f"coupling factor carried from stack s{j} ({stacks[j] * 1e3:.1f} mm): this stack was not on the "
                    "cross-section's Pareto set before coupling")
            points_out = tuple(PointGoal(p, rpm, t, u[p].torque_nm, ur[p]) for p, rpm, t in points)
        else:
            rel = em = {p: 0.0 for p in POINTS}
            rip = dict(ur)
            src, unsettled, passes, why = "", False, None, ""
            points_out = tuple(PointGoal(p, rpm, t, u[p].torque_nm, ur[p]) for p, rpm, t in points)
        env = e.envelope
        torque = float(env.torque[_base_index(env, req)]) * (1 + em["base"])
        power = float(env.power[-1]) * (1 + em["top"])
        if not why and not torque >= margin * req.peak_torque_nm:
            why = "coupled torque"
        if not why and not power >= margin * req.peak_power_w:
            why = "coupled power"
        out.append(Goals(**g, torque_base_nm=torque, power_top_w=power, ripple_base=rip["base"], ripple_top=rip["top"],
                         ripple=max(rip["base"], rip["top"]), ripple_uncoupled_base=ur["base"],
                         ripple_uncoupled_top=ur["top"], ripple_uncoupled=max(ur["base"], ur["top"]),
                         coupling_rel_base=rel["base"] if src else _NAN, coupling_rel_top=rel["top"] if src else _NAN,
                         coupling_passes=passes, coupling_unsettled=unsettled, coupling_from=src, meets=not why,
                         reason=why, points=points_out, note=note))
    return out
