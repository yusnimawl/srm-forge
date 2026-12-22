"""Coupled stroke: the drive's least-copper stroke checked with every phase solved at once.

The drive envelope simulates phase A on its own map (the other phases open) and sums the phases with no mutual
coupling. Here the phase currents over one rotor pole pitch are solved with every phase excited in the same field
solve (`srmcore.maps.stroke.stroke_values`, on the reference-turns design), which gives the coupled flux of each
phase, the torque of all phases at once and the incremental inductance matrix. The start is the drive model's state:
every phase carries phase A's least-copper current shifted by its stroke angle. Each pass then runs the joint drive
model (`drive.joint`): the voltage equations of all phases at once, at phase A's firing angles and current limit
(phase j shifted by j·τ/q), on the map's own flux of each phase plus the difference of the pass's flux and
incremental inductance from the map's, linearised at the pass's currents. Its currents are the next pass's, a
Newton step on the whole stroke; the passes repeat until the currents settle. The mutual flux of phase j (its
coupled flux minus the map's flux at its own current, phase A's map read at θ - j·τ/q) is reported; it lumps the
other phases' flux and the cross-saturation they cause.

Shaft torque follows builder's call B11 of the generate spec: the stroke is asked for EM torque = required x
(1 + allowance), and the constant required x allowance is taken off as the loss torque."""
import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from srmcore.maps.end_winding import end_winding_inductance, with_end_winding
from srmcore.maps.run import MapResult
from srmcore.maps.stroke import (
    DEFAULT_STROKE_ANGLES,
    StrokeValues,
    stroke_angles,
    stroke_values,
)
from srmcore.model.design import Design, RadialSRMParams

from ..sizing.winding import Winding
from ..stack import RATED_ALLOWANCE
from ..turns import END_IMAGE_FACTOR, rescale_turns, restack, turns_scale
from .envelope import N_THETA, StrokeTrace, _tables, capped_map, min_copper_stroke
from .joint import joint_stroke, map_l_inc, map_values, model_flux
from .ripple import ripple

COUPLING_TOL = 0.005     # largest RMS change of a phase current between passes at which the coupled stroke has settled
FLUX_TOL = 0.01          # largest flux residual (predicted minus solved flux, over the peak flux) of a settled stroke
MAX_PASSES = 4           # all-phase solves per coupled stroke
CONTINUATION = (0.5, 0.25)  # coupling strengths tried in turn when the full joint model finds no valid stroke
STEP_UP = (0.5, 0.25)      # shares of the gap to full strength tried above the last pass's reduced strength
STEP_DOWN = (0.25, 0.5)    # shares of the gap down to CONTINUATION[0] tried below the last pass's strength first

# solve(angles (n_t,), phase currents (n_t, q) A, start) -> StrokeValues with psi (Wb-turns), torque (N·m) and the
# incremental inductance matrix l_inc (H; None falls back to the map's own, no mutual terms) of the chosen winding on
# the target machine, end winding included.
PhaseSolve = Callable[[np.ndarray, np.ndarray, "np.ndarray | None"], StrokeValues]


@dataclass(frozen=True, eq=False)
class CoupledStroke:
    """The coupled stroke at one operating point. Torques are shaft torques (EM torque minus `loss_torque_nm`) in
    N·m; means and ripples are over the stroke angles of one rotor pole pitch. `uncoupled` is the drive model: the
    map's torque at the first stroke's current, the phases summed with no coupling. `coupling_rel` is (coupled -
    uncoupled) / uncoupled mean shaft torque. Currents are phase currents, A, of the last solve: `currents[:, j]` is
    phase j's own current at the stroke angles, `i_rms_phases` its RMS, and `i_rms` and `i_peak` the largest over
    the phases (`i_rms_uncoupled` likewise over the drive model's currents); `current` and `mutual_flux` are phase
    A's columns. `passes` counts all-phase solves; `last_change` is the largest over the phases of the RMS change of
    the phase current that the joint drive model of the last pass makes, relative to its RMS (NaN when it found no
    valid stroke); `flux_residual` is the largest difference between the last pass's flux and the flux the previous
    pass's joint model predicted at its currents (the drive model's own map flux for the first pass), over the
    pass's peak flux; `unsettled` is true unless the last pass has a change under the tolerance and, from the second
    pass on, a flux residual under `FLUX_TOL` (so also when a joint run found no valid stroke). `torque_drive_nm` is the least-copper
    stroke's torque on the drive's own table angles minus the loss torque; it differs from `torque_uncoupled_nm` by
    the sampling at the stroke angles. `torque_first_pass_nm` is the coupled torque at the drive model's own currents
    (no joint run) and `torque_uncoupled_fe_nm` the phase-A-alone solve summed over the phases (None unless asked): the
    difference between it and `torque_uncoupled_nm` is the map's interpolation error, not coupling.
    `mutual_asymmetry` is the largest difference between the mutual flux of any phase, moved to phase A's angle, and
    phase A's own, over phase A's peak flux, in the last solve: how far the phases' mutual paths differ. `strength` is
    the coupling strength of the last pass's joint run (1 the full model, below 1 a `CONTINUATION` step; NaN when no
    strength gave a valid stroke)."""
    rpm: float
    required_nm: float
    em_nm: float                      # EM torque asked of the stroke
    loss_torque_nm: float
    theta_on: float
    theta_off: float
    current_limit: float
    torque_uncoupled_nm: float
    torque_coupled_nm: float
    coupling_rel: float
    ripple_uncoupled: float
    ripple_coupled: float
    i_rms: float
    i_peak: float
    i_rms_uncoupled: float
    passes: int
    last_change: float
    unsettled: bool
    torque_first_pass_nm: float
    mutual_asymmetry: float
    angles: np.ndarray                # (n_t,) stroke angles, rad
    torque: np.ndarray                # (n_t,) coupled shaft torque
    torque_uncoupled: np.ndarray      # (n_t,) uncoupled shaft torque
    current: np.ndarray               # (n_t,) phase-A current of the last solve
    mutual_flux: np.ndarray           # (n_t,) mutual flux of phase A of the last solve, Wb-turns
    i_rms_phases: np.ndarray          # (q,) RMS current of each phase, last solve
    currents: np.ndarray              # (n_t, q) phase currents of the last solve
    mutual: np.ndarray                # (n_t, q) mutual flux of each phase of the last solve, Wb-turns
    torque_drive_nm: float = float("nan")    # the drive model's own shaft torque (its table angles, not the stroke angles)
    torque_uncoupled_fe_nm: float | None = None
    flux_residual: float = float("nan")      # the last pass's predicted minus solved flux, over its peak flux
    strength: float = float("nan")           # coupling strength of the last pass's joint run (NaN: none valid)


def _shift_sum(values: np.ndarray, angles: np.ndarray, tau: float, q: int) -> np.ndarray:
    """Σ_j values(θ - j·τ/q) of a phase-A trace sampled at `angles` (periodic over tau)."""
    return sum(np.interp(angles - j * tau / q, angles, values, period=tau) for j in range(q))


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x))))


@dataclass(frozen=True, eq=False)
class UncoupledStroke:
    """The drive model's least-copper stroke at one point, read at the stroke angles with no coupling: every phase
    carries phase A's current shifted by its stroke angle, and the torque is the map's torque of the phases summed.
    `torque` is shaft torque (EM minus `loss_torque_nm`), `currents` the phase currents (n_t, q)."""
    first: StrokeTrace
    tables: object
    angles: np.ndarray
    currents: np.ndarray
    torque: np.ndarray
    em_nm: float
    loss_torque_nm: float

    @property
    def torque_nm(self) -> float:
        return float(np.mean(self.torque))

    @property
    def ripple(self) -> float:
        return ripple(self.torque)


def _phase_currents(traces, angles: np.ndarray, grid: np.ndarray, tau: float, q: int) -> np.ndarray:
    """Phase currents (n_t, q) at the stroke angles from the per-phase traces in phase A's frame."""
    return np.stack([np.interp(angles - j * tau / q, grid[:-1], traces[j], period=tau) for j in range(q)], axis=1)


def uncoupled_on_map(result: MapResult, machine: RadialSRMParams, bus_voltage: float, resistance: float,
                     current_limit: float, rpm: float, required_nm: float, angles: np.ndarray, *,
                     allowance: float = RATED_ALLOWANCE, n_theta: int = N_THETA,
                     continuous: bool = True) -> UncoupledStroke | None:
    """The uncoupled stroke at shaft torque `required_nm` (EM torque = required x (1 + `allowance`)) on the chosen
    winding's map `result`, capped at `current_limit`; no field solve. None when no stroke reaches the EM torque.
    With `continuous` False the stroke is a single pulse (`drive.envelope.min_copper_stroke`)."""
    if not required_nm > 0:
        raise ValueError(f"required torque {required_nm} N·m must be positive")
    angles = np.asarray(angles, dtype=float)
    q, tau = machine.n_phases, 2 * math.pi / machine.n_rotor_poles
    loss = required_nm * allowance
    em = required_nm + loss
    capped = capped_map(result, current_limit)
    first: StrokeTrace | None = min_copper_stroke(capped, machine, bus_voltage, resistance, rpm, em, n_theta=n_theta,
                                                  continuous=continuous)
    if first is None:
        return None
    t = _tables(capped, tau, first.current_limit, n_theta)
    i0 = _phase_currents([first.current] * q, angles, t.theta, tau, q)
    _, unc = map_values(t, angles, i0)
    return UncoupledStroke(first, t, angles, i0, unc - loss, em, loss)


def _strengths(level: float) -> tuple[float, ...]:
    """The coupling strengths a pass tries in turn, the first valid joint run kept: the full model first; after a
    pass at reduced strength `level`, strengths part way from it to full (`STEP_UP`) and then `level` again; then
    strengths part way from `level` down to the first `CONTINUATION` strength (`STEP_DOWN`), so one failed pass
    does not throw the climb back to the start; then the `CONTINUATION` strengths below `level`."""
    up = () if level >= 1.0 else tuple(level + (1.0 - level) * f for f in STEP_UP) + (level,)
    floor = CONTINUATION[0]
    down = tuple(level - (level - floor) * f for f in STEP_DOWN) if level > floor else ()
    tried = (1.0,) + up + down + tuple(s for s in CONTINUATION if s < level)
    return tuple(dict.fromkeys(tried))


def coupled_on_map(result: MapResult, machine: RadialSRMParams, bus_voltage: float, resistance: float,
                   current_limit: float, rpm: float, required_nm: float, solve: PhaseSolve, angles: np.ndarray, *,
                   allowance: float = RATED_ALLOWANCE, tol: float = COUPLING_TOL, max_passes: int = MAX_PASSES,
                   uncoupled_fe: bool = False, n_theta: int = N_THETA, continuous: bool = True) -> CoupledStroke | None:
    """The coupled stroke on the chosen winding's map `result` (phase A excited, end winding included), with
    `solve` the all-phase solve in the same units (see `PhaseSolve`). `current_limit` is the winding's current limit
    (A, the map is capped there as the thermal rating caps it) and `angles` the stroke angles over one rotor pole
    pitch. Every pass solves all phases at the current phase currents; the joint drive model (`drive.joint`: the
    map's own flux of each phase plus the pass's flux and incremental inductance matrix less the map's, linearised
    there; the map's own incremental inductance, no mutual terms, when `solve` gives none) runs every phase at phase
    A's firing angles (phase j shifted by j·τ/q) and current limit and gives the next currents. The stroke has
    settled at a pass when the joint model moves the currents by less than `tol` (largest phase RMS change over its
    RMS) and, from the second pass on, the flux the previous pass's joint model predicted at these currents is within
    `FLUX_TOL` of the pass's flux. The first pass settles on the change alone: its joint model already carries the
    solve's flux at these currents, and the flux residual it reports (the solve against the map) is the map's own
    error plus the mutual flux. When the full joint model gives no valid stroke at a pass (its periodic state does
    not converge, or a phase needs more than the current limit and is not a single pulse), the pass tries reduced
    coupling strengths (`joint_stroke(strength=)`, the corrections scaled down; `_strengths`) and steps to the first
    valid stroke's currents; the next pass solves at those currents, closer to the coupled stroke, so the full model
    is linearised nearer its solution. After a pass at a reduced strength the next pass tries strengths part way from
    it to full before that strength again, so the strength climbs back towards full as the linearisation moves and
    does not stall at a reduced strength whose own solution has stopped moving. A pass at reduced strength never
    settles; `strength` records the last pass's. With no valid stroke at any strength the stroke is unsettled with no change. A pass whose change is larger
    than the previous pass's takes half the step. None
    when no stroke reaches the EM torque. `continuous` False starts from a single-pulse stroke (`uncoupled_on_map`);
    the joint passes are not restricted."""
    if max_passes < 1:
        raise ValueError("max_passes must be at least 1")
    base = uncoupled_on_map(result, machine, bus_voltage, resistance, current_limit, rpm, required_nm, angles,
                            allowance=allowance, n_theta=n_theta, continuous=continuous)
    if base is None:
        return None
    return settle_stroke(base, machine, bus_voltage, resistance, rpm, required_nm, solve,
                         tol=tol, max_passes=max_passes, uncoupled_fe=uncoupled_fe)


def settle_stroke(base: UncoupledStroke, machine: RadialSRMParams, bus_voltage: float, resistance: float,
                  rpm: float, required_nm: float, solve: PhaseSolve, *, tol: float = COUPLING_TOL,
                  max_passes: int = MAX_PASSES, uncoupled_fe: bool = False) -> CoupledStroke:
    """Settle fixed firing angles and a current limit on the coupled drive model.

    The caller supplies a periodic map stroke at these operating conditions. A specified control can
    miss the requested torque. Convergence only tests the coupling, not the achieved output.
    """
    if max_passes < 1 or not base.first.valid:
        raise ValueError("need a valid initial stroke and at least one coupling pass")
    angles = base.angles
    q, tau = machine.n_phases, 2 * math.pi / machine.n_rotor_poles
    loss, em, first, t = base.loss_torque_nm, base.em_nm, base.first, base.tables

    i0 = base.currents
    currents = i0
    predicted, _ = map_values(t, angles, currents)      # the drive model's flux at its own currents
    start = None
    change, residual, valid, settled = float("nan"), float("nan"), True, False
    last_change = math.inf
    level = 1.0                                       # coupling strength of the last valid joint run
    for p in range(1, max_passes + 1):
        vals = solve(angles, currents, start)
        start = vals.a
        if p == 1:
            first_torque = vals.torque
        l_inc = vals.l_inc if vals.l_inc is not None else map_l_inc(t, angles, currents)
        peak = float(np.abs(vals.psi).max()) or 1.0
        residual = float(np.abs(vals.psi - predicted).max()) / peak
        strength, trace = 1.0, None
        for s in _strengths(level):
            run = joint_stroke(t, angles, vals.psi, currents, l_inc, rpm=rpm, bus_voltage=bus_voltage,
                               resistance=resistance, theta_on=first.theta_on, theta_off=first.theta_off, strength=s)
            if run.valid:
                strength, trace = s, run
                break
        if trace is None:
            valid, change = False, float("nan")
            break
        level = strength
        step = trace.currents_at(angles) - currents
        ref = np.sqrt(np.mean(np.square(currents), axis=0))
        moved = np.sqrt(np.mean(np.square(step), axis=0))
        change = float(np.max(np.where(ref > 0, moved / np.where(ref > 0, ref, 1.0), 0.0)))
        if strength == 1.0 and change < tol and (p == 1 or residual < FLUX_TOL):
            settled = True
            break
        if p == max_passes:
            break
        if change > last_change:
            step = 0.5 * step
        last_change = change
        predicted = model_flux(t, angles, vals.psi, currents, l_inc, currents + step)
        currents = currents + step
    own, _ = map_values(t, angles, currents)
    mutual = vals.psi - own                           # (n_t, q)
    peak = float(np.abs(own[:, 0]).max()) or 1.0
    asym = max((float(np.abs(np.interp(angles + j * tau / q, angles, mutual[:, j], period=tau) - mutual[:, 0]).max())
                for j in range(1, q)), default=0.0) / peak
    fe_unc = None
    if uncoupled_fe:
        alone = np.zeros_like(i0)
        alone[:, 0] = i0[:, 0]
        fe_unc = float(np.mean(_shift_sum(solve(angles, alone, None).torque, angles, tau, q))) - loss
    coupled = vals.torque - loss
    uncoupled = base.torque
    c_mean, u_mean = float(np.mean(coupled)), float(np.mean(uncoupled))
    rms_phases = np.sqrt(np.mean(np.square(currents), axis=0))
    return CoupledStroke(
        rpm=float(rpm), required_nm=float(required_nm), em_nm=em, loss_torque_nm=loss,
        theta_on=first.theta_on, theta_off=first.theta_off, current_limit=first.current_limit,
        torque_uncoupled_nm=u_mean, torque_coupled_nm=c_mean,
        coupling_rel=(c_mean - u_mean) / u_mean if u_mean != 0 else float("nan"),
        ripple_uncoupled=ripple(uncoupled), ripple_coupled=ripple(coupled),
        i_rms=float(rms_phases.max()), i_peak=float(np.abs(currents).max()),
        i_rms_uncoupled=float(np.sqrt(np.mean(np.square(i0), axis=0)).max()),
        passes=p, last_change=change, unsettled=not (valid and settled), strength=strength if valid else float("nan"),
        torque_first_pass_nm=float(np.mean(first_torque - loss)), mutual_asymmetry=asym, angles=angles, torque=coupled,
        torque_uncoupled=uncoupled, current=currents[:, 0], mutual_flux=mutual[:, 0], i_rms_phases=rms_phases,
        currents=currents, mutual=mutual, torque_drive_nm=first.torque_avg - loss, torque_uncoupled_fe_nm=fe_unc,
        flux_residual=residual)


def winding_map(raw: MapResult, ref: Design, w: Winding, machine: RadialSRMParams | None = None) -> MapResult:
    """The map of winding `w` on `machine` (the reference machine with another stack, default the reference
    machine itself) from `raw`, the 2D map of `ref` at its turns: restacked, end winding of `machine` added at the
    reference turns, turns rescaled; as stage 2 builds it."""
    m = ref.machine if machine is None else machine
    stacked = restack(raw, ref.machine, m)
    return rescale_turns(with_end_winding(stacked, end_winding_inductance(m, image_factor=END_IMAGE_FACTOR)),
                         turns_scale(ref.machine, w))


def fe_solve(static, ref: Design, w: Winding, machine: RadialSRMParams | None = None, *, solver: str = "ngsolve",
             workers: int | None = None, cache_dir=None, progress: Callable[[int, int], None] | None = None,
             cancel: Callable[[], bool] | None = None, with_l_inc: bool = True) -> PhaseSolve:
    """The all-phase solve for winding `w`: each stroke is solved on `ref` (its turns and stack) with coil current =
    phase current x k, k = turns / (paths x ref turns), so the ampere-turns are the physical ones; flux scales by
    k x the stack ratio plus the end winding k² L_end i of each phase (L_end of `machine` at the reference turns),
    torque by the stack ratio. The incremental inductance is the derivative of that flux in the phase current:
    k² x (the stack ratio x the reference design's L_inc + L_end on the diagonal); with `with_l_inc` False the solves
    leave it out (`l_inc` None, the cache key of the values alone)."""
    m = ref.machine if machine is None else machine
    if m.model_dump(exclude={"stack_length"}) != ref.machine.model_dump(exclude={"stack_length"}):
        raise ValueError("the target machine must differ from the reference machine only in stack_length")
    k = turns_scale(ref.machine, w)
    s = m.stack_length / ref.machine.stack_length
    l_end = end_winding_inductance(m, image_factor=END_IMAGE_FACTOR)

    def solve(angles, currents, start):
        v = stroke_values(static, ref, angles, currents * k, solver=solver, workers=workers, cache_dir=cache_dir,
                          progress=progress, cancel=cancel, start=start, with_l_inc=with_l_inc)
        l_inc = None if v.l_inc is None else k * k * (s * v.l_inc + l_end * np.eye(currents.shape[1]))
        return StrokeValues(v.angles, k * s * v.psi + k * k * l_end * currents, s * v.torque, v.a, l_inc)
    return solve


def coupled_stroke(raw: MapResult, ref: Design, w: Winding, bus_voltage: float, rpm: float, required_nm: float, *,
                   machine: RadialSRMParams | None = None, resistance: float | None = None,
                   allowance: float = RATED_ALLOWANCE, static=None, n_angles: int = DEFAULT_STROKE_ANGLES,
                   solver: str = "ngsolve", workers: int | None = None, cache_dir=None,
                   progress: Callable[[int, int], None] | None = None, cancel: Callable[[], bool] | None = None,
                   tol: float = COUPLING_TOL, max_passes: int = MAX_PASSES, uncoupled_fe: bool = False,
                   solve: PhaseSolve | None = None) -> CoupledStroke | None:
    """The coupled stroke of winding `w` at `rpm` and shaft torque `required_nm`. `raw` is the 2D map of `ref`, the
    reference-turns design (no end winding); `machine` is the target machine, `ref.machine` with another stack length
    (default `ref.machine`). `resistance` defaults to the winding's. The all-phase solves run on `ref` with
    `n_angles` stroke angles (warm-started from the previous pass); `solve` replaces them (tests). `static` is the
    mesh of `ref` (built when None)."""
    m = ref.machine if machine is None else machine
    result = winding_map(raw, ref, w, m)
    if static is None:
        from srmcore.mesh import build_machine_mesh
        static = build_machine_mesh(ref)
    angles = stroke_angles(static, 2 * math.pi / m.n_rotor_poles, n_angles)
    if solve is None:
        solve = fe_solve(static, ref, w, m, solver=solver, workers=workers, cache_dir=cache_dir, progress=progress,
                         cancel=cancel)
    return coupled_on_map(result, m, bus_voltage, w.resistance if resistance is None else resistance, w.current,
                          rpm, required_nm, solve, angles, allowance=allowance, tol=tol, max_passes=max_passes,
                          uncoupled_fe=uncoupled_fe)
