"""Continuous and peak torque per speed from the hot-spot limit: root finding on a thermal solver, losses from a callable."""
import copy
import dataclasses
import math
from dataclasses import dataclass
from typing import Callable, Literal

from concurrent.futures.process import BrokenProcessPool

import numpy as np

from srmapp.thermal_fields import KINDS, ThermalFields
from srmcore.maps import build_map
from srmcore.maps.end_winding import end_winding_inductance, with_end_winding
from srmcore.model.errors import WorkerCrashed
from srmcore.maps.stroke import stroke_angles
from srmcore.model.design import Design
from srmcore.maps.validation import MEASURED_GAP, UncertaintyBudget
from srmcore.materials.library import load_material
from srmcore.mesh import build_machine_mesh
from srmcore.post.rotor_stress import OVERSPEED, GapClosure, RotorStress, gap_closure, rotor_stress
from srmcore.thermal.domain import thermal_domain
from srmcore.thermal.model import Temperatures, ThermalLoad, ThermalRunaway
from srmcore.thermal.solve import HotSpot, ThermalSolver

from . import __version__
from .case import CaseInputs, map_request
from .cooling import (PEAK_ZERO, ROWS, STACK_RULE, STEADY_ZERO, TORQUE_ROWS, CoolingSetup, K_IRON_HI, K_IRON_HI_CONTINUOUS,
                      coefficients, stack_ask, stack_k)
from .drive.envelope import envelope, min_copper_stroke
from .evaluate import END_IMAGE_FACTOR, Evaluation
from .losses import N_ANGLES, _capped, check_loss_data, phase_current_samples, stroke_losses
from .mechanical import mechanical_loss
from .requirements import Boost, Requirements
from .sizing.estimates import coil_side_area
from .sizing.generator import REFERENCE_TURNS
from .sizing.winding import Winding
from .thermal_load import load_fn, point_heat, stroke_ac_parts
from .thermal_network import build_network
from .turns import rescale_turns, turns_scale

BRACKET_REL = 0.01       # stop when the bracket is under this share of the envelope torque
TOL_K = 0.5              # or when the hot spot is this close below the limit
MAX_EVALS = 12
STEPS0, STEPS_MAX, STEP_TOL_K = 50, 3200, 0.1
BIG_K = 1000.0           # excess assigned to an infeasible torque (no stroke, or runaway)


@dataclass(frozen=True)
class SpeedRating:
    rpm: float
    envelope_nm: float      # shaft torque: the EM envelope less the loss torque of the stroke at it (`ThermalContext.shaft_top`)
    continuous_nm: float
    peak_nm: float
    continuous_hot_spot: HotSpot
    peak_hot_spot: HotSpot
    rotor_c: float
    rotor_peak_c: float
    bore_c: float
    bore_peak_c: float
    n_evaluations: int
    transient_steps: int
    note: str = ""
    start_nm: float | None = None


@dataclass(frozen=True)
class BudgetShare:
    row: str
    rpm: float
    hot_spot_rise_k: float


def _kind_mean(problem, t: Temperatures, kind: str) -> float:
    d = problem.domain
    sel = np.flatnonzero(d.element_kind == kind)
    if len(sel) == 0:
        return float("nan")
    tri = d.triangles[sel]
    p = d.nodes[tri]
    area = 0.5 * np.abs((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0]))
    return float(np.average(t.field[tri].mean(axis=1), weights=area))


def _illinois(f, a, fa, pa, b, fb, span):
    """Root of f on [a, b], f(a) <= 0 < f(b); f(x) -> (value, payload). Returns the feasible end (x, value, payload)."""
    side, evals = 0, 0
    fa_w, fb_w = fa, fb
    while b - a >= BRACKET_REL * span and not (-TOL_K < fa <= 0) and evals < MAX_EVALS - 2:
        x = b - fb_w * (b - a) / (fb_w - fa_w)
        x = min(max(x, a + 1e-9 * span), b - 1e-9 * span)
        fx, px = f(x)
        evals += 1
        if fx <= 0:
            a, fa, fa_w, pa = x, fx, fx, px
            if side == -1:
                fb_w *= 0.5
            side = -1
        else:
            b, fb, fb_w = x, fx, fx
            if side == 1:
                fa_w *= 0.5
            side = 1
    return a, fa, pa


def peak_transient(solver: ThermalSolver, start: Temperatures, load: Callable, duration_s: float):
    """Transient from `start` under `load`, step count doubled until the end hot spot moves under STEP_TOL_K.
    Returns (final state, steps, hot spot at the maximum over the trace); raises ThermalRunaway."""
    n, last = STEPS0, None
    while True:
        tr = solver.transient(start, load, duration_s, n)
        end = tr.hot_spot_c[-1]
        if (last is not None and abs(end - last) < STEP_TOL_K) or n >= STEPS_MAX:
            break
        last, n = end, 2 * n
    # the trace holds no locations: the maximum is paired with the hot-spot location of the end state
    return tr.final, n, HotSpot(float(tr.hot_spot_c.max()), solver.hot_spot(tr.final).location)


def _search(envelope_nm: float, start_nm: float | None, steady: Callable, peak: Callable):
    """The bracket search shared by the nominal, worst-case and stack ratings. `steady(torque)` gives (excess K over the
    limit, state or None); `peak(torque, start_state)` gives (excess K, payload or None); BIG_K marks an infeasible
    torque. Returns (continuous, peak, steady state, peak payload, note)."""
    f0, t0 = steady(0.0)
    if f0 > 0:
        return 0.0, 0.0, t0, None, "no steady state within the hot-spot limit at zero torque"
    fe, te = steady(envelope_nm)
    if fe <= 0:
        cont, t_c = envelope_nm, te
    else:
        cont, _, t_c = _illinois(steady, 0.0, f0, t0, envelope_nm, fe, envelope_nm)
    if cont >= envelope_nm:
        return cont, cont, t_c, None, ""

    note = ""
    t_start = t_c
    if start_nm is None:
        note = ("no continuous requirement: the peak starts from the rated continuous state, "
                "so it is about the continuous rating")
    elif start_nm < cont:
        _, t_start = steady(max(start_nm, 0.0))
        if t_start is None:
            t_start = t_c
    else:
        note = "required continuous torque at or above the rated continuous: the peak starts from the rated continuous state"

    transient = lambda torque: peak(torque, t_start)  # noqa: E731
    fp, pe = transient(envelope_nm)
    if fp <= 0:
        return cont, envelope_nm, t_c, pe, note
    fc, pc = transient(cont)   # bracket start: the hot spot at the continuous torque from the start state
    if fc > 0:
        note = (note + "; " if note else "") + "the continuous torque exceeds the limit from the start state: peak = continuous"
        return cont, cont, t_c, pc, note
    pk, _, payload = _illinois(transient, cont, fc, pc, envelope_nm, fp, envelope_nm)
    return cont, pk, t_c, payload, note


def rate_speed(rpm: float, envelope_nm: float, limit_c: float, peak_duration_s: float,
               solver_for: Callable[[], ThermalSolver], load_at: Callable[[float], Callable | None],
               start_nm: float | None = None, keep: list | None = None) -> SpeedRating:
    """Rate one speed. `n_evaluations` counts torques for which `load_at` gave a load and a solve ran: one per steady
    torque and one per transient torque (the step-doubling re-solves of a transient are not counted). The stack rating
    (`rate_speed_stack`) counts one per stack point, each of which is about ten solves.
    `transient_steps` is the step count of the final peak torque. `keep`, when given, receives `(t_c, t_p)` once: the
    steady and the end-of-peak temperatures behind the returned rating (None where there is no such state)."""
    solver = solver_for()
    n_eval = 0

    def steady(torque):
        nonlocal n_eval
        load = load_at(torque)
        if load is None:
            return BIG_K, None
        n_eval += 1
        try:
            t = solver.steady(load)
        except ThermalRunaway:
            return BIG_K, None
        return solver.hot_spot(t).temperature_c - limit_c, t

    def peak(torque, t_start):
        nonlocal n_eval
        load = load_at(torque)
        if load is None:
            return BIG_K, None
        n_eval += 1
        try:
            final, n, top = peak_transient(solver, t_start, load, peak_duration_s)
        except ThermalRunaway:
            return BIG_K, None
        return top.temperature_c - limit_c, (final, n, top)

    cont, pk, t_c, payload, note = _search(envelope_nm, start_nm, steady, peak)
    t_p, steps, peak_max = payload if payload else (None, 0, None)
    if keep is not None:
        keep.append((t_c, t_p))
    none_spot = HotSpot(float("nan"), "none")
    hs_c = solver.hot_spot(t_c) if t_c else none_spot
    hs_p = peak_max if peak_max is not None else (solver.hot_spot(t_p) if t_p else hs_c)
    z = lambda t, k: _kind_mean(solver.problem, t, k) if t else float("nan")  # noqa: E731
    return SpeedRating(rpm, envelope_nm, cont, pk, hs_c, hs_p, z(t_c, "rotor_iron"), z(t_p or t_c, "rotor_iron"),
                       z(t_c, "stator_iron"), z(t_p or t_c, "stator_iron"), n_eval, steps, note, start_nm)


def rate_speed_stack(ctx, rpm: float, envelope_nm: float, start_nm: float | None) -> tuple[SpeedRating, dict[str, float]]:
    """rate_speed's search with f(T) = stack hot spot - limit (S6). Returns the rating and the row costs at the rated
    continuous torque ({} when it is 0). Hot spots are nominal + stack at the nominal location; rotor and bore
    temperatures are the nominal set's at that torque."""
    limit, duration = ctx.limit, ctx.req.peak_duration_s
    n_eval = 0

    def steady(torque):
        nonlocal n_eval
        try:
            p = stack_steady(ctx, rpm, torque)
        except ThermalRunaway:
            return BIG_K, None
        if p is None:
            return BIG_K, None
        n_eval += 1
        return p.hot.temperature_c - limit, p

    def peak(torque, start):
        nonlocal n_eval
        try:
            p = stack_peak(ctx, rpm, torque, start, duration)
        except ThermalRunaway:
            return BIG_K, None
        if p is None:
            return BIG_K, None
        n_eval += 1
        return p.hot.temperature_c - limit, p

    cont, pk, t_c, p_p, note = _search(envelope_nm, start_nm, steady, peak)
    problem = ctx.at(rpm, frozenset())[1].problem    # the domain for the kind means; no factorisation
    nan = float("nan")
    hs_c = t_c.hot if t_c else HotSpot(nan, "none")
    hs_p = p_p.hot if p_p else hs_c
    t_n = t_c.nominal if t_c else None
    t_pn = p_p.nominal if p_p else None
    z = lambda t, k: _kind_mean(problem, t, k) if t else nan  # noqa: E731
    sr = SpeedRating(rpm, envelope_nm, cont, pk, hs_c, hs_p, z(t_n, "rotor_iron"), z(t_pn or t_n, "rotor_iron"),
                     z(t_n, "stator_iron"), z(t_pn or t_n, "stator_iron"), n_eval, p_p.steps if p_p else 0, note, start_nm)
    return sr, (dict(t_c.costs) if t_c and cont > 0 else {})


# The FE showed the centrifugal growth up to 9.4 % low (docs/r5-thermal-results.md); the gap uses the unsafe-side correction.
GROWTH_LOW = 0.094
_TORQUE_TOL = 1e-9
DRAG_TOL = 1e-3          # a stroke is enough when its torque is within this of the torque plus loss torque it must cover
WARM_KEEP = 6          # field solutions held as starts for later strokes (the newest)
WARM_NEAR = 0.4         # largest relative coil-current distance at which a held solution starts an angle
DRAG_MAX_STROKES = 6     # secant steps converge in a few solves; hitting the cap means slow convergence or a shaft torque no stroke reaches


@dataclass(frozen=True)
class BoostRating:
    """The largest shaft torque held for the boost duration at the boost bus voltage. `binding`: `heat` when the hot spot
    sets it; `current` when the envelope top is reached and its stroke peaks at the winding current limit; `voltage`
    when the envelope top is reached below that limit. `start_nm` is the torque of the steady state the boost starts from."""
    rpm: float
    torque_nm: float
    power_w: float
    binding: Literal["heat", "current", "voltage"]
    hot_spot: HotSpot
    start_nm: float


CURRENT_BINDING_REL = 0.01   # the top stroke is current-bound when its peak is within this of the winding current limit


def _boost_search(envelope_nm: float, lo_nm: float, peak: Callable):
    """The largest torque in [lo, envelope] whose peak excess `peak(torque)` -> (K over the limit, payload) is <= 0.
    Returns (torque, payload, reached the envelope). Over the limit at `lo` the torque is `lo`."""
    lo_nm = min(lo_nm, envelope_nm)
    fp, pe = peak(envelope_nm)
    if fp <= 0:
        return envelope_nm, pe, True
    fc, pc = peak(lo_nm)
    if fc > 0:
        return lo_nm, pc, False
    t, _, payload = _illinois(peak, lo_nm, fc, pc, envelope_nm, fp, envelope_nm)
    return t, payload, False


@dataclass(frozen=True)
class Rating:
    nominal: tuple[SpeedRating, ...]
    rated: tuple[SpeedRating, ...]        # the statistical stack (S6)
    shares: tuple[BudgetShare, ...]
    limit_c: float
    insulation_class: str
    cooling: CoolingSetup
    stress: RotorStress
    gap: dict[str, GapClosure]
    torque_factor: float
    n_strokes: int
    notes: tuple[str, ...]
    srmapp_version: str
    worst: tuple[SpeedRating, ...] = ()   # every row at its unfavourable end at once (S7)
    boost_n_strokes: int = 0                       # the boost pass's strokes, included in n_strokes
    boost: tuple["BoostRating", ...] = ()          # rated set (statistical stack), per rating speed; empty without `Requirements.boost`
    boost_nominal: tuple["BoostRating", ...] = ()  # no row unfavourable


def gap_cases(machine, rotor, stator, max_speed_rpm: float, sets) -> dict[str, GapClosure]:
    """Gap closure at top speed and overspeed, continuous and peak. Each case takes the temperatures of the rated speed
    whose thermal growth closes the gap most, since the rotor may reach top speed hot from any speed of the set; a speed
    whose temperatures for that case are not finite is left out, and when no speed has them the last set is kept (its
    closure is then not finite). Without expansion data every speed gives the same centrifugal growth and the last set
    is kept. The centrifugal growth is raised by 1/(1 - `GROWTH_LOW`) for the FE comparison."""
    def exp(m):
        return getattr(m.thermal, "expansion", None) if m.thermal is not None else None
    out: dict[str, GapClosure] = {}
    for key, factor, temps in (("continuous_max", 1.0, lambda r: (r.rotor_c, r.bore_c)),
                               ("continuous_overspeed", OVERSPEED, lambda r: (r.rotor_c, r.bore_c)),
                               ("peak_max", 1.0, lambda r: (r.rotor_peak_c, r.bore_peak_c)),
                               ("peak_overspeed", OVERSPEED, lambda r: (r.rotor_peak_c, r.bore_peak_c))):
        seen = [r for r in sets if all(math.isfinite(t) for t in temps(r))] or [sets[-1]]
        cands = [gap_closure(machine, rotor.density, rotor.mechanical, exp(rotor), exp(stator),
                             factor * max_speed_rpm, *temps(r)) for r in seen]
        gc = cands[-1] if cands[-1].closure is None else max(cands, key=lambda c: c.closure)
        grown = gc.centrifugal / (1.0 - GROWTH_LOW)
        out[key] = dataclasses.replace(gc, centrifugal=grown,
                                       closure=None if gc.closure is None else gc.closure + grown - gc.centrifugal)
    return out


def iron_factor(coeffs, trace) -> float:
    """The rated iron factor for a stroke: the continuous-conduction one when the flux does not die away (`psi_on` > 0)."""
    return coeffs.iron_factor_continuous if trace.psi_on > 0 else coeffs.iron_factor


def required_torques(req: Requirements, rpm: float) -> tuple[float | None, float]:
    """(continuous torque or None, peak torque) in N·m the requirements ask for at `rpm`."""
    omega = max(rpm, req.base_speed_rpm) * 2 * math.pi / 60
    cont = None if req.continuous_power_w is None else req.continuous_power_w / omega
    return cont, req.peak_torque_nm if rpm <= req.base_speed_rpm else req.peak_power_w / omega


def rating_speeds(req: Requirements, n_speeds: int = 6) -> list[float]:
    """The base speed and linspace(max/n_speeds, max, n_speeds), ascending."""
    return sorted({req.base_speed_rpm} | {round(float(x), 6) for x in
                                          np.linspace(req.max_speed_rpm / n_speeds, req.max_speed_rpm, n_speeds)})


class ThermalContext:
    """Everything a rating needs before the speed loop: hot winding, meshes, the coefficient and network cache, the
    rescaled map, the stroke cache, `load_at` and `solver_for`. `result_ref` is the reference-turns map with the end
    winding added, or a callable returning it (called after the refusal probe, so a refusal costs no map)."""

    def __init__(self, req: Requirements, ref: Design, result_ref, w: Winding, *, em_budget: UncertaintyBudget | None = None,
                 n_angles: int = N_ANGLES, solver: str = "ngsolve", workers: int | None = None, cache_dir=None,
                 cancel: Callable[[], bool] | None = None, progress: Callable[[str, int, int], None] | None = None):
        self.req, self.ref, self.w = req, ref, w
        self.solver_name, self.workers, self.cache_dir, self.cancel, self.progress = solver, workers, cache_dir, cancel, progress
        # the machine with the chosen winding's turns and fill (what the evaluation's design holds)
        self.machine = machine = ref.machine.model_copy(update={
            "turns_per_pole": w.turns, "fill_factor": w.turns * w.copper_area / coil_side_area(ref.machine)})
        self.setup, self.limit = req.cooling, req.hot_spot_limit_c
        self.fill = machine.fill_factor
        self.q, self.tau = machine.n_phases, 2 * math.pi / machine.n_rotor_poles
        rho = load_material(machine.materials.coil).resistivity_at
        self.hot = dataclasses.replace(w, resistance=w.resistance * rho(self.limit) / rho(req.winding_temperature_c))
        self.static = build_machine_mesh(ref)
        self.domain = thermal_domain(self.static, ref.machine)
        g = MEASURED_GAP["peak_torque"]
        self.em_total = None if em_budget is None else em_budget.total["peak_torque"] - g / (1 - g)
        self.iron = (machine.materials.stator, machine.materials.rotor)
        self.cache: dict = {}
        self.strokes: dict = {}
        self.warm: list = []     # (coil currents, node vectors) of the latest solved strokes, oldest first
        self.band: dict = {}
        self.at(rating_speeds(req)[0], frozenset())     # refusals before any map or stroke solve
        if callable(result_ref):
            result_ref = result_ref()
        self.result = rescale_turns(result_ref, turns_scale(ref.machine, w))
        self.angles = stroke_angles(self.static, self.tau, n_angles)
        self.capped = _capped(self.result, w.current)
        self.scale = w.turns / (w.paths * REFERENCE_TURNS)
        self.wire = req.wires[w.wire] if w.wire is not None and req.wire_mode else None
        self._env: dict = {}
        self._reach: dict = {}

    def with_boost(self, boost: Boost, progress: Callable[[str, int, int], None] | None = None) -> "ThermalContext":
        """A copy for the boost: the boost bus voltage and duration, the mesh, domain, coefficient and network cache,
        band fractions and rescaled map shared, own stroke, envelope and reach caches (all depend on the voltage)."""
        c = copy.copy(self)
        c.req = self.req.model_copy(update={"bus_voltage_v": boost.bus_voltage_v, "peak_duration_s": boost.duration_s})
        c.strokes, c.warm, c._env, c._reach, c.progress = {}, list(self.warm), {}, {}, progress
        return c

    def check(self) -> None:
        if self.cancel is not None and self.cancel():
            raise InterruptedError("rating cancelled")

    def envelope_at(self, speeds: list[float]) -> dict[float, float]:
        """Peak torque of the envelope (winding current limit, no j_limit) per speed."""
        key = tuple(speeds)
        if key not in self._env:
            env = envelope(self.result, self.ref.machine, self.req.bus_voltage_v, self.hot.resistance, speeds,
                           current_limit=self.w.current)
            self._env[key] = {rpm: float(env.torque[k]) for k, rpm in enumerate(speeds)}
        return self._env[key]

    def at(self, rpm: float, rows: frozenset):
        if (rpm, rows) not in self.cache:
            c = coefficients(self.setup, self.machine, rpm, rows, self.em_total, fill=self.fill)
            self.cache[rpm, rows] = (c, build_network(self.domain, self.machine, self.hot, self.fill, c, self.setup,
                                                      iron_materials=self.iron))
        return self.cache[rpm, rows]

    def stroke(self, rpm: float, torque: float):
        key = (rpm, torque)
        if key not in self.strokes:
            self.check()
            req = self.req
            trace = min_copper_stroke(self.capped, self.ref.machine, req.bus_voltage_v, self.hot.resistance, rpm,
                                      torque * (1.0 - _TORQUE_TOL))
            sl = None
            if trace is not None:
                coil = phase_current_samples(trace.current, self.angles, self.tau, self.q) * self.scale
                sl = stroke_losses(self.static, self.ref, self.angles, coil, rpm, solver=self.solver_name,
                                   workers=self.workers, cache_dir=self.cache_dir, cancel=self.cancel,
                                   cut_process=req.cut_process, fractions=self.band, start=self._start(coil))
                if sl.fields.a is not None:
                    self.warm = (self.warm + [(coil, sl.fields.a)])[-WARM_KEEP:]
                ac = None if self.wire is None else stroke_ac_parts(sl, trace, self.hot, self.wire, self.machine,
                                                                    self.limit, rpm)
                # the rating reads only the loss results; the fields (about 100 MB per stroke) stay in the npz cache
                sl = dataclasses.replace(sl, fields=None, ac_parts=ac)
            self.strokes[key] = None if sl is None else (trace, sl)
            if self.progress is not None:
                self.progress("strokes", len(self.strokes), len(self.strokes))
        return self.strokes[key]

    def _start(self, coil):
        """Per angle the held solution whose coil currents are nearest (relative distance at most WARM_NEAR), else None."""
        if not self.warm:
            return None
        peak = np.abs(coil).max(axis=1)
        dist = []
        for held, _ in self.warm:
            scale = np.maximum(peak, np.abs(held).max(axis=1))
            dist.append(np.abs(coil - held).max(axis=1) / np.where(scale > 0, scale, 1.0))
        dist = np.array(dist)
        best = dist.argmin(axis=0)
        return [self.warm[b][1][k] if dist[b, k] <= WARM_NEAR else None for k, b in enumerate(best)]

    def solver_for(self, rpm, rows):
        return lambda: ThermalSolver(self.at(rpm, rows)[1].problem)

    def _drag_terms(self, rpm, rows):
        """Torque factor, iron factor, speed (rad/s) and the set's mechanical loss (W; the same for every torque)."""
        coeffs = self.at(rpm, rows)[0]
        mech = mechanical_loss(self.machine, self.req.bearing, rpm, unfavourable="mechanical_loss" in rows)
        return coeffs, rpm * 2 * math.pi / 60, mech

    def shaft_top(self, rpm, rows, em_top):
        """The shaft torque whose stroke ask stays within the EM envelope `em_top`: the loss torque of the stroke at
        `em_top` comes off em_top / factor. The stroke at the shaft top can carry more iron loss than the stroke at
        `em_top`; it then needs more EM torque than the envelope gives, `load_at` finds no stroke there and returns
        None, and `rate_speed` brackets down and stays on the feasible side, within its 1 % stop rule.
        Returns (torque, fell_back); fell_back is true when no stroke reaches `em_top`, and the top is
        then em_top / factor."""
        coeffs, omega, mech = self._drag_terms(rpm, rows)
        s = self.stroke(rpm, em_top)
        if s is None:
            return em_top / coeffs.torque_factor, True
        loss = (s[1].iron_w * iron_factor(coeffs, s[0]) + mech.total_w) / omega
        return max(em_top / coeffs.torque_factor - loss, 0.0) * (1.0 - DRAG_TOL), False

    @staticmethod
    def _need(coeffs, omega, mech, torque, s):
        """EM torque the stroke `s` must give to cover the shaft `torque` plus its loss torque."""
        trace, sl = s
        return (torque + (sl.iron_w * iron_factor(coeffs, trace) + mech.total_w) / omega) * coeffs.torque_factor

    def need(self, rpm, rows, torque):
        """EM torque (N·m) the covering stroke of the shaft `torque` must give for the set `rows`; 0 for torque <= 0;
        None when no stroke covers it."""
        if torque <= 0:
            return 0.0
        s = self.covering_stroke(rpm, rows, torque)
        if s is None:
            return None
        coeffs, omega, mech = self._drag_terms(rpm, rows)
        return self._need(coeffs, omega, mech, torque, s)

    def reaches(self, rpm, em_nm):
        """A stroke of at least `em_nm` exists (drive model only, no FE)."""
        key = (rpm, em_nm)
        if key not in self._reach:
            self._reach[key] = min_copper_stroke(self.capped, self.ref.machine, self.req.bus_voltage_v,
                                                 self.hot.resistance, rpm, em_nm * (1.0 - _TORQUE_TOL)) is not None
        return self._reach[key]

    def stack_top(self, rpm, em_top):
        """Stack shaft top (S6): T_0 less the root-sum-square of the single-row shortfalls T_0 - T_r over TORQUE_ROWS.
        Returns (torque, any set fell back)."""
        t0, fb = self.shaft_top(rpm, frozenset(), em_top)
        tops = {}
        for r in TORQUE_ROWS:
            tops[r], f = self.shaft_top(rpm, frozenset({r}), em_top)
            fb = fb or f
        return max(0.0, t0 - math.sqrt(sum(max(0.0, t0 - t) ** 2 for t in tops.values()))), fb

    def covering_stroke(self, rpm, rows, torque):
        """The (trace, losses) of a stroke that covers the shaft `torque` (> 0) plus the loss torque, or None when no
        stroke reaches it. `torque` is at the shaft: the stroke must also cover the iron, windage and friction torque.
        All the iron loss counts as drag torque (safe side: part of the core loss is supplied electrically, so this
        understates the shaft torque)."""
        coeffs, omega, mech = self._drag_terms(rpm, rows)
        ask, need, hist = torque * coeffs.torque_factor, float("nan"), []
        n, secant = 0, False
        while n < DRAG_MAX_STROKES:
            s = self.stroke(rpm, ask)
            if s is None:
                if not secant:
                    return None
                ask, secant = need, False   # a secant ask can pass the EM envelope; the plain step does not
                continue
            n += 1
            trace, sl = s
            need = self._need(coeffs, omega, mech, torque, s)
            if trace.torque_avg >= need * (1.0 - DRAG_TOL):
                return s
            hist.append((ask, need))
            nxt = need
            secant = False
            if len(hist) >= 2:   # secant step on the fixed point a = need(a)
                (a0, n0), (a1, n1) = hist[-2:]
                den = 1.0 - (n1 - n0) / (a1 - a0) if a1 != a0 else 0.0
                if den > 0:
                    nxt = a1 + (n1 - a1) / den
                    secant = math.isfinite(nxt) and nxt > 0 and nxt != need
            ask = nxt if math.isfinite(nxt) and nxt > 0 else need
        raise RuntimeError(f"no stroke covers the shaft torque {torque:g} N.m plus the loss torque within "
                           f"{DRAG_MAX_STROKES} strokes at {rpm:g} rpm (last need {need:g} N.m)")

    def _heat(self, rpm, rows, s):
        coeffs, _, mech = self._drag_terms(rpm, rows)
        trace, sl = s
        return point_heat(sl, trace, self.domain, self.static, self.hot, self.wire, self.machine, self.limit,
                          iron_factor(coeffs, trace), rpm, mech)

    def loss_at(self, rpm, rows, torque):
        """Copper, iron and mechanical loss (W) at the shaft `torque` (> 0), or None when no stroke covers it. DC copper
        is at the hot-spot limit temperature (its upper end). Skin and proximity loss scale as 1/rho, so at that
        temperature they are at their low end; they are taken at the hot-spot limit temperature."""
        s = self.covering_stroke(rpm, rows, torque)
        if s is None:
            return None
        coeffs, _, mech = self._drag_terms(rpm, rows)
        heat = self._heat(rpm, rows, s)
        copper = self.q * heat.i_rms ** 2 * self.hot.resistance + heat.skin_ref_w + heat.prox_ref_w
        return LossPoint(rpm, torque, copper, s[1].iron_w * iron_factor(coeffs, s[0]), mech.total_w)

    def load_at(self, rpm, rows):
        net = self.at(rpm, rows)[1]
        domain = self.domain

        def load(torque: float):
            if torque <= 0:
                zero = ThermalLoad(np.zeros(len(domain.triangles)), {})
                return lambda t: zero
            s = self.covering_stroke(rpm, rows, torque)
            if s is None:
                return None
            return load_fn(self._heat(rpm, rows, s), net, self.machine, self.hot)
        return load


@dataclass(frozen=True)
class LossPoint:
    rpm: float
    torque_nm: float
    copper_w: float
    iron_w: float
    mechanical_w: float

    @property
    def total_w(self) -> float:
        return self.copper_w + self.iron_w + self.mechanical_w


def loss_proxy(ctx: ThermalContext, n_speeds: int = 6, rows: frozenset = frozenset(ROWS)) -> dict[float, LossPoint | None]:
    """The loss at the required continuous power for each rating speed from the base speed up; {} without a
    continuous power requirement. None where no stroke covers the shaft torque."""
    req = ctx.req
    if req.continuous_power_w is None:
        return {}
    return {rpm: ctx.loss_at(rpm, rows, req.continuous_power_w / (rpm * 2 * math.pi / 60))
            for rpm in rating_speeds(req, n_speeds) if rpm >= req.base_speed_rpm}


def thermal_context(req: Requirements, ref: Design, result_ref, w: Winding, *, em_budget: UncertaintyBudget | None = None,
                    n_angles: int = N_ANGLES, solver: str = "ngsolve", workers: int | None = None, cache_dir=None,
                    cancel: Callable[[], bool] | None = None,
                    progress: Callable[[str, int, int], None] | None = None) -> ThermalContext:
    """Raises MissingLossData, MissingCoolingData and ValueError (no thermal data) before any solve."""
    check_loss_data(ref)
    return ThermalContext(req, ref, result_ref, w, em_budget=em_budget, n_angles=n_angles, solver=solver, workers=workers,
                          cache_dir=cache_dir, cancel=cancel, progress=progress)


NO_STROKE = "no stroke reaches the required torque"   # an EM limit at the rated torque factor
HOT_SPOT_ABOVE = "hot spot above the limit"             # continuous or peak, or a thermal runaway


@dataclass(frozen=True)
class RequirementCheck:
    holds: bool
    rpm: float | None                      # first failing speed
    continuous_hot_c: tuple[float, ...]    # per checked speed; nan where no continuous torque is required
    peak_hot_c: tuple[float, ...]
    notes: tuple[str, ...]
    reason: str = ""                       # NO_STROKE or HOT_SPOT_ABOVE at the failing speed; empty when it holds
    which: str = ""                        # "continuous" or "peak": the torque that failed; empty when it holds
    hot_c: float = float("nan")            # hot spot at the failing torque; nan for a runaway or no stroke
    headroom_k: float = float("nan")       # smallest limit - hot spot over the checked torques, the failing one included


def check_requirement(ctx: ThermalContext, n_speeds: int = 6, rows: frozenset | None = None) -> RequirementCheck:
    """Whether the required continuous torque (steady state) and the required peak torque (`peak_duration_s`, from
    that steady state) stay under the hot-spot limit at every rating speed. Stops at the first failing speed; a
    torque no stroke reaches fails. `rows` None is the rated check, the statistical stack (STACK_RULE: nominal hot
    spot plus the root-sum-square of the one-sided row costs, linked rows summed first; reach under the same rule in
    torque units). A frozenset is that one set at its unfavourable end (frozenset() nominal, frozenset(ROWS) the
    worst case)."""
    req = ctx.req
    cont_hot, peak_hot, notes, heads = [], [], [], []
    if req.continuous_power_w is None:
        notes.append("no continuous power required: continuous not checked")

    def hot(rpm, solver, load_at, torque, start=None):
        if rows is None:
            p = stack_steady(ctx, rpm, torque) if start is None else stack_peak(ctx, rpm, torque, start, req.peak_duration_s)
            return None if p is None else (p.hot.temperature_c, p)
        load = load_at(torque)
        if load is None:
            return None
        if start is None:
            t = solver.steady(load)
            return solver.hot_spot(t).temperature_c, t
        return peak_transient(solver, start, load, req.peak_duration_s)[2].temperature_c, None

    for rpm in rating_speeds(req, n_speeds):
        cont, peak = required_torques(req, rpm)
        solver = load_at = None
        if rows is not None:
            solver, load_at = ctx.solver_for(rpm, rows)(), ctx.load_at(rpm, rows)
        reason, which, bad = "", "", float("nan")
        try:
            if cont is not None:
                which = "continuous"
                r = hot(rpm, solver, load_at, cont)
                if r is None:
                    reason = NO_STROKE
                else:
                    start = r[1]
                    cont_hot.append(r[0])
                    heads.append(ctx.limit - r[0])
                    if r[0] > ctx.limit:
                        reason, bad = HOT_SPOT_ABOVE, r[0]
            else:
                cont_hot.append(float("nan"))
                start = hot(rpm, solver, load_at, 0.0)[1]
            if not reason:
                which = "peak"
                r = hot(rpm, solver, load_at, peak, start)
                if r is None:
                    reason = NO_STROKE
                else:
                    peak_hot.append(r[0])
                    heads.append(ctx.limit - r[0])
                    if r[0] > ctx.limit:
                        reason, bad = HOT_SPOT_ABOVE, r[0]
        except ThermalRunaway:
            reason = HOT_SPOT_ABOVE
        if reason:
            notes.append(f"{rpm:.0f} rpm: {reason}")
            return RequirementCheck(False, rpm, tuple(cont_hot), tuple(peak_hot), tuple(notes), reason, which, bad,
                                    min(heads, default=float("nan")))
    return RequirementCheck(True, None, tuple(cont_hot), tuple(peak_hot), tuple(notes),
                            headroom_k=min(heads, default=float("nan")))


def rate(inputs: CaseInputs, evaluation: Evaluation, *, em_budget: UncertaintyBudget | None = None,
         n_speeds: int = 6, n_angles: int = N_ANGLES, solver: str = "ngsolve", workers: int | None = None,
         cache_dir=None, progress: Callable[[str, int, int], None] | None = None,
         cancel: Callable[[], bool] | None = None) -> Rating:
    """Continuous and peak torque per speed from the hot-spot limit: nominal, rated (the statistical stack of the
    budget rows) and worst (every row at its unfavourable end at once). Temperature fields, rotor stress and gap
    closure come from the worst case. Speeds: the base speed and linspace(max/n_speeds, max, n_speeds). The envelope that tops the
    bracket has no current-density limit. Raises MissingLossData, MissingCoolingData and ValueError (no winding, no
    thermal data) before any stroke solve, and InterruptedError when `cancel` fires. `progress(step, done, total)`:
    "strokes" (each distinct stroke solved; the count is not known up front, so total = done) and "thermal" (speeds
    done of all)."""
    w = evaluation.winding
    if evaluation.status != "ok" or w is None:
        raise ValueError(f"the evaluation has no winding (status {evaluation.status!r})")
    req = inputs.requirements
    ref, i_map, _ = map_request(inputs)

    def reference_map():
        result = build_map(ref, i_map, solver=solver, workers=workers, cache_dir=cache_dir, cancel=cancel)
        if not result.complete:
            raise InterruptedError("map cancelled")
        return with_end_winding(result, end_winding_inductance(ref.machine, image_factor=END_IMAGE_FACTOR))

    ctx = thermal_context(req, ref, reference_map, w, em_budget=em_budget, n_angles=n_angles, solver=solver,
                          workers=workers, cache_dir=cache_dir, cancel=cancel, progress=progress)
    return rate_context(ctx, em_budget=em_budget, n_speeds=n_speeds, progress=progress)


def _fields(ctx, speeds, kept) -> ThermalFields:
    d = ctx.domain
    n = len(d.nodes)
    ends = tuple(ctx.at(speeds[0], frozenset(ROWS))[1].end_lumps.values())
    nan_row = np.full(n, np.nan, np.float32)
    end = lambda t: max(t.lumps[x] for x in ends) if t is not None else float("nan")  # noqa: E731
    rows = lambda i: np.array([t[i].field if t[i] is not None else nan_row for t in kept], np.float32).reshape(len(kept), n)  # noqa: E731
    return ThermalFields(
        d.nodes.astype(np.float32), d.triangles.astype(np.int32),
        np.array([KINDS.index(k) for k in d.element_kind], np.uint8), np.array(speeds, float),
        rows(0), rows(1), np.array([end(t[0]) for t in kept]), np.array([end(t[1]) for t in kept]))


def rate_context(ctx: ThermalContext, *, em_budget: UncertaintyBudget | None = None, n_speeds: int = 6,
                 progress: Callable[[str, int, int], None] | None = None,
                 fields_out: Callable[[ThermalFields], None] | None = None) -> Rating:
    """The rating of `rate` from the speed loop on, for a prepared context. `fields_out`, when given, is called once
    with the worst case's temperature fields."""
    req, machine, limit, setup = ctx.req, ctx.machine, ctx.limit, ctx.setup
    speeds = rating_speeds(req, n_speeds)
    env = ctx.envelope_at(speeds)
    at, strokes, check = ctx.at, ctx.strokes, ctx.check
    solver_for, load_at, domain = ctx.solver_for, ctx.load_at, ctx.domain

    notes: list[str] = []
    if setup.placeholder:
        notes.append("cooling uses owner placeholders (ambient, housing or jacket dimensions and flow): ratings are not final")
    nodes = ", ".join(f"x{k:g} at {f:.0f} Hz" for f, k in K_IRON_HI)
    cont = ", ".join(f"x{k:g} at {f:.0f} Hz" for f, k in K_IRON_HI_CONTINUOUS)
    notes.append(f"iron loss rated at {nodes} (linear between) for single-pulse strokes, and {cont} for "
                 f"continuous-conduction strokes (K_IRON_HI, K_IRON_HI_CONTINUOUS)")
    probe = mechanical_loss(machine, req.bearing, req.max_speed_rpm)
    notes.extend(probe.notes)
    notes.append("windage heats the rotor iron and bearing friction heats the end caps; the rated set takes the high end of both bands")
    notes.append("no measured continuous thermal case: the continuous rating has no measured check (spec §1 item 4)")
    if em_budget is None:
        notes.append("the EM budget was not computed: the EM torque row uses the 10 % floor")

    nominal, rated, worst, shares = [], [], [], []
    kept: list = []
    for k, rpm in enumerate(speeds):
        omega = max(rpm, req.base_speed_rpm) * 2 * math.pi / 60
        start = None if req.continuous_power_w is None else req.continuous_power_w / omega
        top = env[rpm]
        ratings = []

        def fell(fell_back):
            if fell_back and "no stroke reaches the EM top" not in " ".join(notes):
                notes.append("no stroke reaches the EM top at some speed: the shaft envelope there ignores the loss torque")

        for rows in (frozenset(), frozenset(ROWS)):
            # SpeedRating.envelope_nm is the shaft envelope: the EM top less the loss torque of the stroke at it
            shaft, fell_back = ctx.shaft_top(rpm, rows, top)
            fell(fell_back)
            ratings.append(rate_speed(rpm, shaft, limit, req.peak_duration_s, solver_for(rpm, rows), load_at(rpm, rows),
                                      start, keep=kept if rows else None))
        nominal.append(ratings[0])
        worst.append(ratings[1])
        stack_env, fell_back = ctx.stack_top(rpm, top)
        fell(fell_back)
        sr, costs = rate_speed_stack(ctx, rpm, stack_env, start)
        rated.append(sr)
        if costs:
            shares.extend(BudgetShare(row, rpm, costs[row]) for row in ROWS)
        else:
            notes.append(f"{rpm:.0f} rpm: rated continuous torque is 0, so no budget shares there")
        if progress is not None:
            progress("thermal", k + 1, len(speeds))
        check()

    boost_n, boost_r, boost_strokes = [], [], 0
    bctx = None
    if req.boost is not None:
        # an output only: any failure here leaves the rating without boost and never fails the evaluation
        try:
            offset = len(strokes)
            bprog = None if progress is None else (lambda step, done, total: progress(step, offset + done, offset + total))
            bctx = ctx.with_boost(req.boost, bprog)
            benv = bctx.envelope_at(speeds)
            for rpm, nom, rt in zip(speeds, nominal, rated):
                omega = max(rpm, req.base_speed_rpm) * 2 * math.pi / 60
                start = None if req.continuous_power_w is None else req.continuous_power_w / omega
                bn, br = _rate_boost(ctx, bctx, rpm, benv[rpm], start, nom.continuous_nm, rt.continuous_nm, notes)
                boost_n.append(bn)
                boost_r.append(br)
                check()
            boost_strokes = sum(v is not None for v in bctx.strokes.values())
            if req.boost.bus_voltage_v != req.bus_voltage_v:
                notes.append(f"boost at {req.boost.bus_voltage_v:g} V is an estimate of the battery voltage under load "
                             f"(bus_voltage_v is {req.bus_voltage_v:g} V)")
        except (InterruptedError, MemoryError, BrokenProcessPool, WorkerCrashed):
            raise
        except Exception as exc:  # noqa: BLE001
            notes.append(f"boost not rated: {exc}")
            boost_n, boost_r = [], []
            boost_strokes = sum(v is not None for v in bctx.strokes.values()) if bctx is not None else 0

    if fields_out is not None:
        fields_out(_fields(ctx, speeds, kept))
    notes.append(f"rated set: {STACK_RULE}; liner and contact summed first; the worst case (every row at its "
                 f"unfavourable end at once) is computed beside")
    notes.append("rotor stress, gap closure and the temperature map use the worst case")
    for r in ratings_notes(nominal, rated, worst):
        notes.append(r)
    c_all, n_all = at(speeds[0], frozenset(ROWS))
    for n in (*c_all.notes, *n_all.notes):
        if n not in notes:
            notes.append(n)

    rotor = load_material(machine.materials.rotor)
    last = worst[-1]
    known = math.isfinite(last.rotor_c)
    if not known:
        notes.append("rotor temperature unknown (no steady state): stress taken at the hot-spot limit temperature")
    stress = rotor_stress(machine, rotor.density, rotor.mechanical, req.max_speed_rpm,
                          last.rotor_c if known else limit)
    gaps: dict[str, GapClosure] = {}
    if rotor.mechanical is None:
        notes.append("the rotor material has no mechanical data: no gap closure")
    else:
        # Every speed with temperatures counts, whatever the top speed gives: a known lower-speed closure above the
        # limit fails the gap check even when the top speed has no steady state.
        stator = load_material(machine.materials.stator)
        def finite(r):
            return all(math.isfinite(t) for t in (r.rotor_c, r.bore_c, r.rotor_peak_c, r.bore_peak_c))
        if not all(finite(r) for r in worst):
            gone = ", ".join(f"{r.rpm:.0f}" for r in worst if not finite(r))
            notes.append(f"gap closure: no steady or peak temperature at {gone} r/min, so those speeds are not covered "
                         f"and the gap check cannot pass")
        gaps = gap_cases(machine, rotor, stator, req.max_speed_rpm, worst)
        notes.append(f"gap closure: centrifugal growth raised by 1/(1 - {GROWTH_LOW}) for the FE comparison")
    coeffs_top = at(speeds[-1], frozenset(ROWS))[0]
    return Rating(tuple(nominal), tuple(rated), tuple(shares), limit, req.insulation_class, setup, stress, gaps,
                  coeffs_top.torque_factor, sum(v is not None for v in strokes.values()) + boost_strokes,
                  tuple(dict.fromkeys(notes)), __version__, tuple(worst), boost_strokes, tuple(boost_r), tuple(boost_n))


def _rate_boost(ctx, bctx, rpm: float, em_top: float, start_nm: float | None, cont_nominal: float,
                cont_rated: float, notes: list[str]) -> tuple[BoostRating, BoostRating]:
    """Nominal and rated (statistical stack) boost at one speed. Only the peak side is searched. The start is the steady
    state of the normal context (normal bus voltage) at the required continuous torque, or at the continuous rating when
    that is lower or there is no requirement; the transients and the strokes behind them are the boost context's. The
    bracket starts at that start torque (not at the continuous rating), so a speed that is heat-bound already at its start
    gives that start torque. A failed start state or a torque no stroke covers counts as over the limit; a speed with no
    boost torque is 0 with binding `heat`. A top with no stroke adds a note and is labelled `voltage`."""
    duration, w = bctx.req.peak_duration_s, ctx.w
    omega = rpm * 2 * math.pi / 60
    top = bctx.stroke(rpm, em_top)    # the envelope top's own stroke tells which limit binds there
    current_bound = top is not None and float(np.max(top[0].current)) >= (1.0 - CURRENT_BINDING_REL) * w.current
    limit, nan = bctx.limit, float("nan")
    failures = (ThermalRunaway, RuntimeError)

    def fell(fell_back):
        if (fell_back or top is None) and not any("no stroke reaches the boost EM top" in n for n in notes):
            notes.append("no stroke reaches the boost EM top at some speed: the boost shaft envelope there ignores the loss torque")

    def record(torque, hot, at_top, lo):
        binding = ("current" if current_bound else "voltage") if at_top else "heat"
        return BoostRating(rpm, torque, torque * omega, binding, hot, lo)

    def failed(lo, why):
        notes.append(f"{rpm:.0f} rpm: boost 0, {why}")
        return BoostRating(rpm, 0.0, 0.0, "heat", HotSpot(nan, "none"), lo)

    # nominal set
    lo = min(cont_nominal, start_nm) if start_nm is not None else cont_nominal
    try:
        load0 = ctx.load_at(rpm, frozenset())(lo)
        t_start = None if load0 is None else ctx.solver_for(rpm, frozenset())().steady(load0)
    except failures as exc:
        load0, t_start = None, None
        why = f"the start state failed ({exc})"
    else:
        why = "no stroke covers the start torque"
    if t_start is None:
        nominal = failed(lo, why)
    else:
        solver = bctx.solver_for(rpm, frozenset())()
        load_at = bctx.load_at(rpm, frozenset())

        def peak_n(torque):
            try:
                load = load_at(torque)
                if load is None:
                    return BIG_K, None
                _, _, hs = peak_transient(solver, t_start, load, duration)
            except failures:
                return BIG_K, None
            return hs.temperature_c - limit, hs

        shaft, fb = bctx.shaft_top(rpm, frozenset(), em_top)
        fell(fb)
        t, hs, at_top = _boost_search(shaft, lo, peak_n)
        nominal = record(t, hs if hs is not None else HotSpot(nan, "none"), at_top, lo)

    # rated set
    lo = min(cont_rated, start_nm) if start_nm is not None else cont_rated
    try:
        start = stack_steady(ctx, rpm, lo)
        why = "no stroke covers the start torque"
    except failures as exc:
        start, why = None, f"the start state failed ({exc})"
    if start is None:
        return nominal, failed(lo, why)

    def peak_r(torque):
        try:
            p = stack_peak(bctx, rpm, torque, start, duration)
        except failures:
            return BIG_K, None
        return (BIG_K, None) if p is None else (p.hot.temperature_c - limit, p)

    shaft, fb = bctx.stack_top(rpm, em_top)
    fell(fb)
    t, p, at_top = _boost_search(shaft, lo, peak_r)
    return nominal, record(t, p.hot if p is not None else HotSpot(nan, "none"), at_top, lo)


def ratings_notes(*sets) -> list[str]:
    return [f"{s.rpm:.0f} rpm: {s.note}" for group in sets for s in group if s.note]


@dataclass(frozen=True)
class StackPoint:
    hot: HotSpot                         # nominal hot spot + stack_k, at the nominal location
    stack_k: float
    costs: dict[str, float]              # every row of ROWS, K
    nominal: Temperatures                # the nominal set's state
    states: dict[str, Temperatures]      # per solved row, for the peak's start
    steps: int = 0                       # peak only: the nominal transient's step count


def stack_reaches(ctx, rpm: float, torque: float) -> bool:
    """S4: every single set has a covering stroke and a stroke exists at the stack ask."""
    if torque <= 0:
        return True
    n0 = ctx.need(rpm, frozenset(), torque)
    asks = {r: ctx.need(rpm, frozenset({r}), torque) for r in TORQUE_ROWS}
    if n0 is None or any(v is None for v in asks.values()):
        return False
    return ctx.reaches(rpm, stack_ask(n0, asks))


def _sets(zero) -> list[tuple[str, frozenset]]:
    return [("", frozenset())] + [(r, frozenset({r})) for r in ROWS if r not in zero]


def stack_steady(ctx, rpm: float, torque: float) -> StackPoint | None:
    """Steady hot spot plus the stack of row costs at shaft `torque`; None when S4 fails; ThermalRunaway propagates."""
    if not stack_reaches(ctx, rpm, torque):
        return None
    hots, states = {}, {}
    for row, rows in _sets(STEADY_ZERO):
        load = ctx.load_at(rpm, rows)(torque)
        if load is None:
            return None
        solver = ctx.solver_for(rpm, rows)()      # per evaluation: a factorisation is not held across speeds
        states[row] = solver.steady(load)
        hots[row] = solver.hot_spot(states[row])
    nominal = states.pop("")
    h0 = hots.pop("")
    costs = {r: max(0.0, hots[r].temperature_c - h0.temperature_c) if r in hots else 0.0 for r in ROWS}
    k = stack_k(costs)
    return StackPoint(HotSpot(h0.temperature_c + k, h0.location), k, costs, nominal, states)


def stack_peak(ctx, rpm: float, torque: float, start: StackPoint, duration_s: float) -> StackPoint | None:
    """Maximum hot spot of each set's peak transient from its own steady start, plus the stack; None when S4 fails."""
    if not stack_reaches(ctx, rpm, torque):
        return None
    tops, finals, steps = {}, {}, 0
    for row, rows in _sets(PEAK_ZERO):
        load = ctx.load_at(rpm, rows)(torque)
        if load is None:
            return None
        solver = ctx.solver_for(rpm, rows)()
        finals[row], n, tops[row] = peak_transient(solver, start.states.get(row, start.nominal), load, duration_s)
        if row == "":
            steps = n
    nominal = finals.pop("")
    h0 = tops.pop("")
    costs = {r: max(0.0, tops[r].temperature_c - h0.temperature_c) if r in tops else 0.0 for r in ROWS}
    k = stack_k(costs)
    return StackPoint(HotSpot(h0.temperature_c + k, h0.location), k, costs, nominal, finals, steps)
