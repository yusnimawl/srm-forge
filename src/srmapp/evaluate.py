"""Stage 2: FEM map of one candidate at its reference turns, then the winding chosen on the rescaled map and its
drive envelope and scores (v0 spec §4.4-4.6, v0a-2 spec §3), and, with `thermal`, the winding checked against the
rated hot-spot limit and rated. Unvalidated. ψ includes the analytic end-winding inductance. Parallel paths and
the RMS current-density limit: small-cycle spec."""
import dataclasses
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

import srmcore
from srmcore.materials import MissingLossData
from srmcore.maps import MapResult, build_map
from srmcore.maps.dataset import cached_map, provenance
from srmcore.maps.grids import GRID_SIZES, aligned_angle, angle_grid, current_grid
from srmcore.mesh.settings import resolve_mesh_settings
from srmcore.maps.end_winding import end_winding_inductance, with_end_winding
from srmcore.maps.results import KeyNumbers, key_numbers
from srmcore.model.design import Design
from srmcore.solvers.factory import make_solver

from . import __version__
from .cooling import MissingCoolingData, ROWS, STACK_RULE, TORQUE_FLOOR
from .curves import MapCurves, map_curves
from .drive.envelope import Envelope
from .limits import Limit, bending_stack_top, gap_limit, hard_limits
from .requirements import Requirements
from .sizing.estimates import active_length, active_mass, active_volume, J_LIMIT, J_PEAK, J_PEAK_SCREEN, coil_side_area, peak_cap_text
from .sizing.generator import Candidate, stack_top
from .sizing.stage1 import Stage1
from .sizing.winding import DENSITY_MAX_TURNS, Winding
from .goals import GoalSettings, Goals, SolveFactory, stack_goals, stack_values
from .stack import at_stack, lower_stack, solve_stack
from .turns import END_IMAGE_FACTOR, _envelope, ripple_note, ScanCancelled, ScanPoint, choose_turns, requirement_ratios, rescale_turns, restack, speed_grid, turns_scale  # noqa: F401

if TYPE_CHECKING:
    from .thermal import LossPoint, Rating, RequirementCheck
    from .thermal_fields import ThermalFields

_NAN = float("nan")
_log = logging.getLogger(__name__)
NOT_RATED = "not thermally rated"
LOSS_ONLY = "loss only"
MAX_THERMAL_CHECKS = 4    # ranked windings checked against the rated hot-spot limit per design, best first


@dataclass(frozen=True)
class StageTwoGrid:
    """Map grid; None takes the design's preset grid (`GRID_SIZES`, 48 x 20 for `full`)."""
    n_angles: int | None = None
    n_currents: int | None = None


@dataclass(frozen=True)
class MapArrays:
    """The map at the chosen turns, end winding included: ψ of the excited circuit only (Wb-turns) and Arkkio
    torque (N·m), both (n_angles, n_currents)."""
    angles: np.ndarray
    currents: np.ndarray
    psi: np.ndarray
    torque: np.ndarray


@dataclass(frozen=True)
class Evaluation:
    id: str
    design: Design              # with the chosen turns per pole and copper fill once a winding is chosen
    status: str                 # "ok", "cancelled", "no_winding", or the name of the exception that stopped it
    error: str                  # failure message; with status "ok", notes such as a scan at its limit or a mass over the limit
    mass_kg: float              # iron plus the chosen winding's copper; iron only without a winding
    winding: Winding | None
    torque_ratio: float         # achieved / required, at base speed
    power_ratio: float          # achieved / required, worst over base..max speed
    peak_power_w: float
    power_density_kw_per_kg: float
    efficiency_base: float      # copper-only, at base speed
    feasible: bool
    envelope: Envelope | None
    key: KeyNumbers | None      # of the map at the chosen turns
    scan: tuple[ScanPoint, ...] = ()
    i_rms_a: float = _NAN       # A, worst phase RMS current over the speed grid, chosen winding
    j_rms: float = _NAN         # A/m², conductor RMS current density at i_rms_a
    map: MapArrays | None = None  # set with status "ok"
    curves: MapCurves | None = None  # set with status "ok"
    j_limit: float = J_LIMIT    # A/m², the RMS current-density limit the winding choice used
    srmapp_version: str = __version__   # the version that made the evaluation
    rating: "Rating | None" = None      # the chosen winding's thermal rating; None when not rated
    rated_continuous_kw_per_kg: float = _NAN   # lowest rated continuous power over base..max speed / mass
    rated_peak_kw_per_kg: float = _NAN         # the same for the rated peak
    srmcore_version: str = srmcore.__version__
    thermal_check: "RequirementCheck | None" = None   # the chosen winding's check; the first failing one when none holds
    active_volume_l: float = _NAN              # litres, stator outer cylinder with the end windings (`active_volume`)
    rated_continuous_kw_per_l: float = _NAN    # as rated_continuous_kw_per_kg, per litre
    rated_peak_kw_per_l: float = _NAN
    limits: tuple[Limit, ...] = ()             # the closed-form hard limits of the chosen design
    nominal_continuous_kw_per_kg: float = _NAN   # as rated_*, from the nominal set (no row unfavourable)
    nominal_peak_kw_per_kg: float = _NAN
    nominal_check: "RequirementCheck | None" = None   # nominal-set check of the best winding when none holds the rated one
    em_peak_kw_per_kg: float = _NAN            # lowest envelope power over base..max speed / mass (no thermal limit)
    continuous_loss_w_per_kg: float = _NAN     # loss-only mode: the largest loss at the continuous power / mass
    loss_points: "tuple[LossPoint, ...]" = ()  # loss-only mode: the loss at each rating speed
    worst_check: "RequirementCheck | None" = None   # all-rows check of the winding thermal_check describes
    worst_continuous_kw_per_kg: float = _NAN   # as rated_*, from Rating.worst
    worst_peak_kw_per_kg: float = _NAN
    boost_kw_per_kg: float = _NAN              # lowest rated boost power over the rating speeds from base up / mass; NaN without boost
    boost_min_kw: float = _NAN                 # that lowest power, kW
    boost_meets: bool | None = None            # boost_min_kw reaches `Requirements.boost.power_w`; None without boost
    boost_binding: str = ""                    # what binds at the speed of the lowest boost power; "" without boost
    goals: "Goals | None" = None               # stage-2 goal values (`goals.stack_goals`); None without goals
    sweep: "tuple[Evaluation, ...]" = ()       # the other swept stacks of the cross-section, with goals

    @property
    def nominal_holds(self) -> bool:
        return self.nominal_check is not None and self.nominal_check.holds

    @property
    def hard_limit_failed(self) -> bool:
        return any(lim.status == "fail" for lim in self.limits)


MAP_MISSING = "map_missing"


def cached_raw_map(design: Design, i_max: float, *, solver: str = "ngsolve", n_angles: int | None = None,
                   n_currents: int | None = None, cache_dir=None) -> MapResult | None:
    """The phase-A map `build_map` would serve from `cache_dir` for these arguments, or None when it is not there.
    Mirrors the grids and provenance of `srmcore.maps.api.build_map`; never solves."""
    if cache_dir is None:
        return None
    default_a, default_i = GRID_SIZES[design.mesh.preset]
    divisions = resolve_mesh_settings(design.machine, design.mesh).band_divisions
    angles = angle_grid(design.machine, divisions, default_a if n_angles is None else n_angles,
                        aligned=aligned_angle(design.machine, "A"))
    currents = current_grid(i_max, default_i if n_currents is None else n_currents)
    return cached_map(cache_dir, provenance(design, angles, currents, "A", make_solver(solver)))


def _failed(candidate: Candidate, stage: Stage1, status: str, error: str, j_limit: float) -> Evaluation:
    return Evaluation(candidate.id, candidate.design, status, error, stage.mass.iron, None,
                      _NAN, _NAN, _NAN, _NAN, _NAN, False, None, None, j_limit=j_limit)


def _rated_kw_per_kg(rating, req: Requirements, field: str, mass: float, which: str = "rated") -> float:
    """Lowest power (kW per `mass` unit: kg, or litres) of the set `which` ("rated", "nominal" or "worst") over the rating
    speeds from the base speed up; nan when the set is empty."""
    rs = () if rating is None else getattr(rating, which)
    if not len(rs):
        return _NAN
    return min(getattr(r, field) * r.rpm * 2 * math.pi / 60 for r in rs if r.rpm >= req.base_speed_rpm) / 1000 / mass


def _boost_fields(rating, req: Requirements, mass: float) -> dict:
    """The boost outputs from the rated boost set (see `Evaluation.boost_*`); the defaults without one."""
    rs = [b for b in getattr(rating, "boost", ()) if b.rpm >= req.base_speed_rpm]
    if not rs:
        return {}
    low = min(rs, key=lambda b: b.power_w)
    return dict(boost_kw_per_kg=low.power_w / 1000 / mass, boost_min_kw=low.power_w / 1000,
                boost_meets=low.power_w >= req.boost.power_w, boost_binding=low.binding)


def _stack_note(stack, worst) -> str:
    head = lambda c: "no hot spot" if math.isnan(c.headroom_k) else f"{c.headroom_k:+.1f} K"  # noqa: E731
    wtxt = "holds" if worst.holds else f"fails at {worst.rpm:.0f} rpm, {worst.reason}"
    return (f"rated check, {STACK_RULE}: {'holds' if stack.holds else 'fails'} (least headroom {head(stack)}); "
            f"worst case (every row at once): {wtxt} ({head(worst)})")


def _em_peak(env: Envelope, req: Requirements, mass: float) -> float:
    """Lowest envelope power over the speeds from the base speed up, kW per kg."""
    return float(np.min(env.power[env.speeds_rpm >= req.base_speed_rpm])) / 1000 / mass


def _torque_first(ranked) -> list:
    """The rated set asks for (1 + TORQUE_FLOOR) x the required torque (no em_budget here), so a winding whose EM
    ratio is below that can hardly hold: those go last (stable sort, best-first inside each group)."""
    return sorted(ranked, key=lambda s: s.worst < 1.0 + TORQUE_FLOOR)


def evaluate_stage2(candidate: Candidate, req: Requirements, stage: Stage1, *, grid: StageTwoGrid = StageTwoGrid(),
                    j_peak: float = J_PEAK, j_limit: float = J_LIMIT,
                    j_peak_max: float | None = None, margin: float = 1.0, max_turns: int = DENSITY_MAX_TURNS,
                    solver: str = "ngsolve", workers: int | None = None, cache_dir=None,
                    progress: Callable[[int, int], None] | None = None,
                    cancel: Callable[[], bool] | None = None, only: Winding | None = None,
                    i_map: float | None = None, on_scan: Callable[[], None] | None = None,
                    scan_workers: int | None = 1,
                    scan_progress: Callable[[int, int], None] | None = None, thermal: bool = True, n_speeds: int = 6,
                    thermal_progress: Callable[[str, int, int], None] | None = None, rate_failed: bool = False,
                    fields_out: "Callable[[ThermalFields], None] | None" = None, loss_only: bool = False,
                    stack_target: float | None = None, stack_m: float | None = None,
                    goals: GoalSettings | None = None, coupled_solve: SolveFactory | None = None,
                    map_cached_only: bool = False) -> Evaluation:
    """`only` evaluates that one winding instead of scanning; `i_map` replaces `stage.i_map` as the map's I_max;
    `on_scan` is called once the map is complete (built or cached), before the winding is chosen. The winding scan
    runs on `scan_workers` processes (None: half the logical CPUs) and reports `scan_progress(done, total)`;
    `cancel` also stops it, with status "cancelled". With `thermal`, up to `MAX_THERMAL_CHECKS` EM-feasible windings
    are checked best-first against the rated hot-spot limit; the first that holds is chosen and rated in full
    (`thermal_progress(step, done, total)`: "windings", "strokes", "thermal"). None holding leaves the best EM winding,
    infeasible; with `rate_failed` that best winding is rated in full anyway. `fields_out` receives the temperature
    fields of every rating made. A refusal (`MissingLossData`, `MissingCoolingData`) makes the design infeasible, unrated (note
    "not thermally rated"); any other error fails the evaluation and is logged. When no winding holds, the best
    winding is also checked with every cooling row at its nominal value (`Evaluation.nominal_check`). `loss_only`
    (needs `thermal=False`) skips the thermal checks and rating: the first EM-feasible winding gets the loss at the
    continuous power for each rating speed (`thermal.loss_proxy`), and the design is infeasible where no stroke
    covers that torque or a refusal comes up. With `stack_target` the stack length is solved (`stack.solve_stack`) on
    the restacked map: the shortest stack whose winding scan has a worst ratio of at least the target; the evaluation
    then runs at that stack, and the first note says so (or that the target was not reached). `stack_m` instead
    evaluates at that stack on the restacked map. `map_cached_only` takes the map from `cache_dir` only and gives
    status `MAP_MISSING` when it is not there. With `goals` the evaluation carries the stage-2 goal values
    (`goals.stack_goals`, coupled numbers at the two goal points) and is infeasible below their hard minimum; its id
    becomes `<candidate id>-s0`, and the other swept stacks (`GoalSettings.stacks`, from the evaluated stack to
    `generator.stack_top`, cut to the longest stack that passes the bending limit, `limits.bending_stack_top`) come back in `Evaluation.sweep` as `<candidate id>-s<k>`. `coupled_solve` replaces the
    all-phase solve (`drive.coupled.fe_solve`) in tests. With `goals.single_pulse` every stroke the evaluation
    chooses is a single pulse: the winding scan, the stack solve, the stack sweep and every envelope; a rated
    evaluation (`thermal`) is refused then, since the rating keeps continuous conduction."""
    if loss_only and thermal:
        raise ValueError("loss_only needs thermal=False")
    continuous = not (goals is not None and goals.single_pulse)
    if (thermal or loss_only) and not continuous:
        raise ValueError("a single-pulse search (goals.single_pulse) needs thermal=False and loss_only=False: the "
                         "rating and the loss proxy keep continuous conduction")
    if stack_m is not None and stack_target is not None:
        raise ValueError("stack_m and stack_target exclude each other")
    design = candidate.design
    machine = design.machine
    try:
        if map_cached_only:
            result = cached_raw_map(design, stage.i_map if i_map is None else i_map, solver=solver,
                                    n_angles=grid.n_angles, n_currents=grid.n_currents, cache_dir=cache_dir)
            if result is None:
                return _failed(candidate, stage, MAP_MISSING, "map not in the cache", j_limit)
        else:
            result = build_map(design, stage.i_map if i_map is None else i_map, solver=solver, workers=workers,
                               n_angles=grid.n_angles, n_currents=grid.n_currents, cache_dir=cache_dir,
                               progress=progress, cancel=cancel)
    except Exception as exc:  # batch boundary: one bad design must not lose the search (not BaseException)
        _log.exception("map of candidate %s failed", candidate.id)
        return _failed(candidate, stage, type(exc).__name__, str(exc), j_limit)
    if not result.complete:
        return _failed(candidate, stage, "cancelled", "map cancelled", j_limit)
    if on_scan is not None:
        on_scan()
    # L_end scales with turns², so the correction at the reference turns stays exact under rescale_turns.
    raw = result
    l_end = end_winding_inductance(machine, image_factor=END_IMAGE_FACTOR)
    result = with_end_winding(raw, l_end)
    cap = stage.j_peak_max if j_peak_max is None else j_peak_max

    def scan(m, r):
        return choose_turns(r, m, req, j_peak=j_peak, j_limit=j_limit, j_peak_max=cap,
                            margin=margin, max_turns=max_turns, only=only, workers=scan_workers,
                            progress=scan_progress, cancel=cancel, continuous=continuous)
    notes = []
    ref, raw_machine, base_stage = design, machine, stage
    scans = {}

    def at(s):
        """(machine, map with end winding, winding choice) at stack s on the restacked map, scanned once."""
        if s not in scans:
            m_s = at_stack(raw_machine, s)
            r_s = with_end_winding(restack(raw, raw_machine, m_s), end_winding_inductance(m_s, image_factor=END_IMAGE_FACTOR))
            scans[s] = (m_s, r_s, scan(m_s, r_s))
        return scans[s]
    try:
        if stack_target is None and stack_m is None:
            choice = scan(machine, result)
            scans[machine.stack_length] = (machine, result, choice)
        else:
            if stack_m is not None:
                machine, result, choice = at(stack_m)
            else:
                def worst(s):
                    return max((p.worst for p in at(s)[2].scan), default=0.0)
                solved = solve_stack(worst, lower_stack(machine, stage, req, stack_target), machine.stack_length, stack_target)
                machine, result, choice = scans[solved.stack_m]
                notes.append(solved.note)
            l_end = end_winding_inductance(machine, image_factor=END_IMAGE_FACTOR)
            design = design.model_copy(update={"machine": machine})
            candidate = dataclasses.replace(candidate, design=design)   # later failures describe the solved stack
            stage = dataclasses.replace(stage, mass=active_mass(machine))
    except ScanCancelled:
        return _failed(candidate, stage, "cancelled", "winding scan cancelled", j_limit)
    except Exception as exc:  # batch boundary, as for the map
        _log.exception("winding choice of candidate %s failed", candidate.id)
        return _failed(candidate, stage, type(exc).__name__, str(exc), j_limit)
    finish = dict(req=req, cap=cap, j_limit=j_limit, j_peak=j_peak, max_turns=max_turns, thermal=thermal,
                  loss_only=loss_only, n_speeds=n_speeds, solver=solver, workers=workers, cache_dir=cache_dir,
                  cancel=cancel, thermal_progress=thermal_progress, fields_out=fields_out, rate_failed=rate_failed,
                  continuous=continuous)
    stacks = [machine.stack_length]
    if goals is not None:
        if goals.stacks > 1:
            top = stack_top(raw_machine, req.max_length_m)
            stacks = stack_values(stacks, bending_stack_top(raw_machine, req, top), goals.stacks)
        if len(stacks) > 1:
            notes.append(f"stack sweep 1 of {len(stacks)}: {machine.stack_length * 1e3:.1f} mm")
    first = _finish(candidate, stage, design, machine, result, l_end, choice, notes, **finish)
    if goals is None or first.status == "cancelled":
        return first
    evals, machines, results = [first], [machine], [result]
    try:
        for k, s in enumerate(stacks[1:], 1):
            m_k, r_k, c_k = at(s)
            d_k = ref.model_copy(update={"machine": m_k})
            e_k = _finish(dataclasses.replace(candidate, design=d_k), dataclasses.replace(base_stage, mass=active_mass(m_k)),
                          d_k, m_k, r_k, end_winding_inductance(m_k, image_factor=END_IMAGE_FACTOR), c_k,
                          [f"stack sweep {k + 1} of {len(stacks)}: {s * 1e3:.1f} mm"], **finish)
            if e_k.status == "cancelled":
                return e_k
            evals.append(e_k)
            machines.append(m_k)
            results.append(r_k)
    except ScanCancelled:
        return _failed(candidate, stage, "cancelled", "winding scan cancelled", j_limit)
    except Exception as exc:  # batch boundary, as for the map
        _log.exception("stack sweep of candidate %s failed", candidate.id)
        return _failed(candidate, stage, type(exc).__name__, str(exc), j_limit)
    try:
        g = stack_goals(evals, machines, results, raw, ref, req, margin, goals, cross_section=candidate.id,
                        solver=solver, workers=workers, cache_dir=cache_dir, cancel=cancel, coupled_solve=coupled_solve)
    except InterruptedError:
        return _failed(candidate, stage, "cancelled", "coupled stroke cancelled", j_limit)
    except ScanCancelled:
        return _failed(candidate, stage, "cancelled", "winding scan cancelled", j_limit)
    except Exception as exc:  # batch boundary, as for the map
        _log.exception("stage-2 goals of candidate %s failed", candidate.id)
        return _failed(candidate, stage, type(exc).__name__, str(exc), j_limit)
    out = [_with_goals(e, gk) for e, gk in zip(evals, g)]
    return dataclasses.replace(out[0], sweep=tuple(out[1:]))


def _with_goals(e: Evaluation, g: Goals) -> Evaluation:
    """`e` with its goal values, renamed `<cross-section>-s<k>`, infeasible below the goals' hard minimum."""
    notes = [n for n in (e.error, g.note) if n]
    if g.reason and e.status == "ok":
        notes.append(f"stage-2 goals: {g.reason}")
    return dataclasses.replace(e, id=f"{g.cross_section}-s{g.stack_index}", goals=g,
                               feasible=bool(e.feasible and g.meets), error="; ".join(notes))


def _finish(candidate: Candidate, stage: Stage1, design: Design, machine, result, l_end: float, choice, notes: list,
            *, req: Requirements, cap: float, j_limit: float, j_peak: float, max_turns: int, thermal: bool,
            loss_only: bool, n_speeds: int, solver: str, workers, cache_dir, cancel, thermal_progress, fields_out,
            rate_failed: bool, continuous: bool = True) -> Evaluation:
    """The evaluation of `candidate` at `machine` (reference turns, the evaluated stack) from its winding choice:
    the loss proxy or the thermal checks and rating, the notes, the limits and the metrics. `continuous` False takes
    single-pulse envelopes only (`turns.choose_turns`)."""
    if choice.point is None:
        cap_text = f" ({peak_cap_text(cap)})" if req.wire_mode and math.isfinite(cap) else ""
        return _failed(candidate, stage, "no_winding",
                       f"no turn count meets the wire, phase current and current-density limits{cap_text}", j_limit)
    point, env, feasible, rating, held = choice.point, choice.envelope, choice.feasible, None, None
    worst = None
    nominal, loss_points, loss_w = None, (), _NAN
    if not thermal:
        notes.append(NOT_RATED)
        notes.append("power check without iron, windage and friction loss (thermal off)")
        if loss_only and choice.ranked:
            from . import thermal as th   # thermal imports this module
            first = _torque_first(choice.ranked)[0]   # the winding the rating tries first
            if first is not point:
                point, env = first, _envelope(result, machine, req, first.winding, speed_grid(req), j_limit, continuous)
            try:
                ctx = th.thermal_context(req, design, result, point.winding, solver=solver, workers=workers,
                                         cache_dir=cache_dir, cancel=cancel)
                proxy = th.loss_proxy(ctx, n_speeds)
            except InterruptedError:
                return _failed(candidate, stage, "cancelled", "thermal check cancelled", j_limit)
            except (MissingLossData, MissingCoolingData) as exc:   # refusals come before any solve
                notes.append(f"{LOSS_ONLY}: {exc}")
                feasible = False
            except Exception as exc:  # batch boundary, as for the map
                _log.exception("loss proxy of candidate %s failed", candidate.id)
                return _failed(candidate, stage, type(exc).__name__, str(exc), j_limit)
            else:
                loss_points = tuple(p for p in proxy.values() if p is not None)
                for rpm, p in proxy.items():
                    if p is None:
                        feasible = False
                        notes.append(f"{LOSS_ONLY}: no stroke reaches the required continuous torque at {rpm:.0f} rpm")
                        break
                else:
                    if loss_points:
                        top = max(loss_points, key=lambda p: p.total_w)
                        loss_w = top.total_w / (stage.mass.iron + point.winding.copper_mass)
                        notes.append(f"{LOSS_ONLY}: continuous loss {loss_w:.0f} W/kg at {top.rpm:.0f} rpm (copper at the "
                                     "hot-spot limit, iron x the rated factor)")
    elif not choice.ranked:
        notes.append(f"no winding is EM-feasible; {NOT_RATED}")
    else:
        from . import thermal as th   # thermal imports this module
        checks = _torque_first(choice.ranked)[:MAX_THERMAL_CHECKS]

        def context(cand):
            return th.thermal_context(req, design, result, cand.winding, solver=solver, workers=workers,
                                      cache_dir=cache_dir, cancel=cancel, progress=thermal_progress)
        refused = False
        try:
            ctx = context(checks[0])
        except InterruptedError:
            return _failed(candidate, stage, "cancelled", "thermal check cancelled", j_limit)
        except (MissingLossData, MissingCoolingData) as exc:   # refusals come before any solve
            notes.append(f"{exc}; {NOT_RATED}")
            refused, feasible = True, False
        except Exception as exc:  # batch boundary, as for the map
            _log.exception("thermal context of candidate %s failed", candidate.id)
            return _failed(candidate, stage, type(exc).__name__, str(exc), j_limit)
        if not refused:
            try:
                first = None
                for done, cand in enumerate(checks):
                    if done:
                        ctx = context(cand)
                    check = th.check_requirement(ctx, n_speeds)
                    if check.holds:
                        held = check
                        point, rating = cand, th.rate_context(ctx, n_speeds=n_speeds, progress=thermal_progress,
                                                           fields_out=fields_out)
                        env = _envelope(result, machine, req, cand.winding, speed_grid(req), j_limit, continuous)
                        worst = th.check_requirement(ctx, n_speeds, rows=frozenset(ROWS))
                        notes.append(_stack_note(check, worst))
                        break
                    first = first or check
                    if thermal_progress is not None:
                        thermal_progress("windings", done + 1, len(checks))
                    if cancel is not None and cancel():
                        return _failed(candidate, stage, "cancelled", "thermal check cancelled", j_limit)
                else:
                    feasible, held, point = False, first, checks[0]   # the winding the note and a failed rating describe
                    env = _envelope(result, machine, req, point.winding, speed_grid(req), j_limit, continuous)
                    left = (f"; checked {len(checks)} of {len(choice.ranked)} EM-feasible windings"
                            if len(choice.ranked) > len(checks) else "")
                    notes.append(f"no winding holds the rated hot-spot limit (statistical stack; best winding: {first.rpm:.0f} rpm, "
                                 f"{first.reason}{left})")
                    if len(checks) > 1:
                        ctx = context(checks[0])
                    nominal = th.check_requirement(ctx, n_speeds, rows=frozenset())
                    worst = th.check_requirement(ctx, n_speeds, rows=frozenset(ROWS))
                    notes.append(_stack_note(first, worst))
                    if rate_failed:
                        rating = th.rate_context(ctx, n_speeds=n_speeds, progress=thermal_progress, fields_out=fields_out)
            except InterruptedError:
                return _failed(candidate, stage, "cancelled", "thermal check cancelled", j_limit)
            except Exception as exc:  # batch boundary, as for the map: a failed solve must not lose the search
                _log.exception("thermal rating of candidate %s failed", candidate.id)
                return _failed(candidate, stage, type(exc).__name__, str(exc), j_limit)
    w = point.winding
    chosen = machine.model_copy(update={"turns_per_pole": w.turns,
                                        "fill_factor": w.turns * w.copper_area / coil_side_area(machine)})
    mass = stage.mass.iron + w.copper_mass
    peak_power = float(np.max(env.power))
    at_base = int(np.argmin(np.abs(env.speeds_rpm - req.base_speed_rpm)))
    k = turns_scale(machine, w)
    scaled = rescale_turns(result, k)
    key = key_numbers(scaled, chosen)
    column = scaled.circuits.index(scaled.excited)
    arrays = MapArrays(scaled.angles, scaled.currents, scaled.psi[..., column], scaled.torque_arkkio)
    i_rms = float(np.max(env.i_rms))
    if not req.wire_mode and w.turns / w.paths >= max_turns:
        notes.append(f"turn scan reached its limit of {max_turns}; more turns may also be feasible")
    if req.switching_frequency_hz is not None and req.phase_current_a is None:
        notes.append("switching_frequency_hz is ignored: the ripple limit needs phase_current_a (the device peak)")
    if req.max_bus_voltage_v is not None and (req.switching_frequency_hz is None or req.phase_current_a is None):
        notes.append("max_bus_voltage_v is ignored: it only sets the current ripple, which needs "
                     "switching_frequency_hz and phase_current_a")
    ripple = ripple_note(result, machine, w, req, j_peak)
    if ripple:
        notes.append(ripple)
    if env.waveforms is not None:
        cont = env.speeds_rpm[np.all(env.waveforms.current > 0, axis=1)]
        if cont.size:
            notes.append("continuous conduction at " + ", ".join(f"{r:g}" for r in cont) + " r/min: the drive model has "
                         "no mutual coupling, so the margin at these speeds is not measured")
    if not choice.feasible and choice.capped:
        notes.append(f"no winding is feasible and the {peak_cap_text(cap)} left out windings that fit the slot; "
                     + ("an explicit j_peak_max above it might allow one" if cap == J_PEAK_SCREEN else
                        "a higher cap might allow one"))
    litres = active_volume(chosen) * 1000
    over_mass = req.max_mass_kg is not None and mass > req.max_mass_kg
    if over_mass:
        notes.append(f"mass {mass:.2f} kg above the {req.max_mass_kg:.2f} kg limit")
    length = active_length(chosen)
    over_length = req.max_length_m is not None and length > req.max_length_m
    if over_length:
        notes.append(f"total length {length * 1e3:.0f} mm above the {req.max_length_m * 1e3:.0f} mm limit")
    limits = (*hard_limits(req, chosen), gap_limit(chosen, rating))
    for lim in limits:
        for text in (lim.note if lim.status != "pass" else "", lim.caveat):
            if text and not any(text in n for n in notes):
                notes.append(text)
    failed_limit = any(lim.status == "fail" for lim in limits)
    return Evaluation(candidate.id, design.model_copy(update={"machine": chosen}), "ok", "; ".join(notes), mass, w,
                      point.torque_ratio, point.power_ratio, peak_power, peak_power / 1000 / mass,
                      float(env.efficiency[at_base]), feasible and not over_mass and not over_length and not failed_limit, env, key, choice.scan,
                      i_rms, i_rms / (w.paths * w.copper_area), arrays,
                      map_curves(arrays, chosen, w, key, l_end * k * k), j_limit, rating=rating,
                      rated_continuous_kw_per_kg=_rated_kw_per_kg(rating, req, "continuous_nm", mass),
                      rated_peak_kw_per_kg=_rated_kw_per_kg(rating, req, "peak_nm", mass),
                      thermal_check=held, active_volume_l=litres,
                      rated_continuous_kw_per_l=_rated_kw_per_kg(rating, req, "continuous_nm", litres),
                      rated_peak_kw_per_l=_rated_kw_per_kg(rating, req, "peak_nm", litres), limits=limits,
                      nominal_continuous_kw_per_kg=_rated_kw_per_kg(rating, req, "continuous_nm", mass, "nominal"),
                      nominal_peak_kw_per_kg=_rated_kw_per_kg(rating, req, "peak_nm", mass, "nominal"),
                      nominal_check=nominal, em_peak_kw_per_kg=_em_peak(env, req, mass),
                      continuous_loss_w_per_kg=loss_w, loss_points=loss_points, worst_check=worst,
                      worst_continuous_kw_per_kg=_rated_kw_per_kg(rating, req, "continuous_nm", mass, "worst"),
                      worst_peak_kw_per_kg=_rated_kw_per_kg(rating, req, "peak_nm", mass, "worst"),
                      **_boost_fields(rating, req, mass))
