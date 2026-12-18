"""Requirements to scored candidates: generate, stage-1 filter, stage-2 evaluation, Pareto set (v0 spec §4)."""
import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol, TypeVar

import numpy as np

from srmcore.materials.library import load_material
from srmcore.maps.validation import GRADE_ALLOWANCE, JS_STEP
from srmcore.model.design import Design, RegionMaterials

from .cooling import TORQUE_FLOOR
from .limits import SEARCH_REQUIRES_PASS, frequency_limit, hard_limits
from .evaluate import Evaluation, StageTwoGrid, evaluate_stage2
from .goals import GoalSettings
from .pareto import pareto_mask
from .requirements import Requirements
from .sizing.estimates import J_PEAK, J_PEAK_SCREEN, J_SCREEN, active_mass
from .sizing.generator import POLE_SETS, sample_candidates
from .sizing.stage1 import BOUND_SHARE, stage1
from .stack import RATED_ALLOWANCE, at_stack, lower_stack, stack_estimate

if TYPE_CHECKING:
    from .thermal_fields import ThermalFields


@dataclass(frozen=True)
class SearchSettings:
    n_candidates: int = 200
    seed: int = 0
    shortlist: int = 40
    grid: StageTwoGrid = field(default_factory=StageTwoGrid)
    materials: RegionMaterials = RegionMaterials(stator="10JNEX900", rotor="10JNEX900")
    margin: float | None = None     # feasible when the worst of torque and power ratio is at least this; None: by grade
    j_peak: float = J_PEAK          # A/m², peak current density that sets each design's I_max (density mode)
    j_limit: float = J_SCREEN       # A/m², wide RMS screen of the winding scan; the thermal rating is the real limit
    preset: Literal["screening", "full"] = "full"   # mesh and grid fidelity of every candidate
    j_peak_max: float | None = None  # A/m², peak conductor current density cap in wire mode; None: J_PEAK_SCREEN
    thermal: bool = True            # rate every feasible design (continuous and peak per speed)
    n_speeds: int = 6               # speeds per rating
    pole_sets: tuple[tuple[int, int, int], ...] = POLE_SETS   # (stator poles, rotor poles, phases)
    per_pole_set: int | None = None  # feasible evaluations per pole set; None: no cap
    loss_only: bool = False         # no rating: EM peak kW/kg and a continuous-loss proxy (needs thermal=False)

    stack_solve: bool = False       # solve each design's stack length for the target instead of sampling it
    rated_allowance: float = RATED_ALLOWANCE   # extra EM torque factor for the loss torque of the rated shaft torque
    stack_target_override: float | None = field(default=None, repr=False)   # replaces the stack target; feasibility keeps resolved_margin
    goals: GoalSettings | None = field(default=None, repr=False)   # stage-2 goals and stack sweep (`goals.GoalSettings`); None: stage 1
    coil_polarity: Literal["grouped", "alternating"] = field(default="grouped", repr=False)   # of every candidate (`RadialSRMParams.coil_polarity`)

    def __post_init__(self):
        if self.coil_polarity not in ("grouped", "alternating"):
            raise ValueError(f"coil_polarity must be 'grouped' or 'alternating', not {self.coil_polarity!r}")
        if self.loss_only and self.thermal:
            raise ValueError("loss_only needs thermal=False")
        if self.rated_allowance < 0:
            raise ValueError("rated_allowance must not be negative")
        if self.goals is not None and self.goals.single_pulse and (self.thermal or self.loss_only):
            raise ValueError("a single-pulse search (goals.single_pulse) needs thermal=False and loss_only=False: the "
                             "rating and the loss proxy keep continuous conduction")

    @property
    def stack_target(self) -> float | None:
        """Worst ratio the stack solve aims for; None without `stack_solve`."""
        if not self.stack_solve:
            return None
        if self.stack_target_override is not None:
            return self.stack_target_override
        return max(self.resolved_margin, 1 + TORQUE_FLOOR) * (1 + self.rated_allowance)

    @property
    def peak_cap(self) -> float:
        return J_PEAK_SCREEN if self.j_peak_max is None else self.j_peak_max

    @property
    def resolved_margin(self) -> float:
        """`margin`, or 1 + JS_STEP + the grade allowance of the worse of the stator and rotor B-H data
        (the material rows of the uncertainty budget): grade A 1.02, B 1.05, C 1.12."""
        if self.margin is not None:
            return self.margin
        worst = max(load_material(self.materials.stator).confidence, load_material(self.materials.rotor).confidence)
        return 1 + JS_STEP + GRADE_ALLOWANCE[worst]


PEAK_BAND_NOTE = ("peak kW/kg is a band from rated to nominal: the peak-heat check (V4) measured one 14 s "
                  "copper-dominated pulse, so the cooling paths and a 30 s peak from warm have no measured check "
                  "(confirm step on the winner)")
NOT_RATED_NOTE = ("no design is recommended: the feasible designs are not thermally rated (thermal is off, or no rating "
                  "could be made), and the recommendation ranks rated designs")
MAX_SAME_FAILURES = 3   # evaluations failing with one status before the search stops


@dataclass(frozen=True)
class SearchResult:
    requirements: Requirements
    sampled: int
    dropped: dict[str, int]
    stage1_rejected: int
    evaluations: tuple[Evaluation, ...]
    cancelled: bool
    limit_rejected: dict[str, int] = field(default_factory=dict)   # candidates failing each hard limit
    dropped_pole_sets: dict[str, str] = field(default_factory=dict)   # "ns/nr" -> reason, removed before sampling
    stopped: str = ""   # why the search stopped early on repeated failures; empty when it did not

    def recommended(self) -> tuple[Evaluation, ...]:
        """Feasible designs with finite rated values, lightest first (ties: higher rated continuous kW/kg first)."""
        return recommended(self.evaluations)

    def margin_sensitive(self) -> tuple[Evaluation, ...]:
        """Evaluated designs lighter than the first recommended one that fail only the rated set: their nominal
        check holds and no hard limit fails."""
        return margin_sensitive(self.evaluations)

    @property
    def recommendation(self) -> Evaluation | None:
        """The first recommended design, unless a lighter evaluated design holds the nominal check."""
        return recommendation(self.evaluations)

    @property
    def notes(self) -> tuple[str, ...]:
        return search_notes(self.evaluations)

    def pareto(self, maximize=(True, True)) -> tuple[Evaluation, ...]:
        """Non-dominated feasible designs over (rated continuous, rated peak) kW/kg; unrated designs are left out."""
        ok = [e for e in self.evaluations if e.feasible and math.isfinite(e.rated_continuous_kw_per_kg)
              and math.isfinite(e.rated_peak_kw_per_kg)]
        if not ok:
            return ()
        values = np.array([[e.rated_continuous_kw_per_kg, e.rated_peak_kw_per_kg] for e in ok])
        return tuple(e for e, keep in zip(ok, pareto_mask(values, maximize)) if keep)


@dataclass(frozen=True)
class PriorEvaluation:
    """What `run_search` needs of an already finished design: its status, feasibility and error text."""
    status: str
    feasible: bool
    error: str = ""


class Rankable(Protocol):
    feasible: bool
    mass_kg: float
    rated_continuous_kw_per_kg: float
    rated_peak_kw_per_kg: float
    nominal_holds: bool
    hard_limit_failed: bool


R = TypeVar("R", bound=Rankable)


class Shortlistable(Protocol):
    feasible: bool
    mass_kg: float
    em_peak_kw_per_kg: float
    continuous_loss_w_per_kg: float


S = TypeVar("S", bound=Shortlistable)


def finalists(evals: Sequence[S], k: int) -> tuple[S, ...]:
    """The first k feasible designs with a finite EM peak kW/kg, ordered by (higher peak, lower loss with NaN last,
    lower mass). The loss only breaks ties; it never removes a design."""
    ok = [e for e in evals if e.feasible and math.isfinite(e.em_peak_kw_per_kg)]
    loss = lambda e: e.continuous_loss_w_per_kg if math.isfinite(e.continuous_loss_w_per_kg) else math.inf
    return tuple(sorted(ok, key=lambda e: (-e.em_peak_kw_per_kg, loss(e), e.mass_kg))[:k])


def recommended(evals: Sequence[R]) -> tuple[R, ...]:
    """Feasible designs with finite rated values, lightest first (ties: higher rated continuous kW/kg first)."""
    ok = [e for e in evals if e.feasible and math.isfinite(e.rated_continuous_kw_per_kg)
          and math.isfinite(e.rated_peak_kw_per_kg)]
    return tuple(sorted(ok, key=lambda e: (e.mass_kg, -e.rated_continuous_kw_per_kg)))


def margin_sensitive(evals: Sequence[R]) -> tuple[R, ...]:
    """Designs lighter than the first recommended one that fail only the rated set: their nominal check holds and
    no hard limit fails."""
    rec = recommended(evals)
    if not rec:
        return ()
    return tuple(e for e in evals if e.mass_kg < rec[0].mass_kg and not e.feasible
                 and e.nominal_holds and not e.hard_limit_failed)


def recommendation(evals: Sequence[R]) -> R | None:
    """The first recommended design, unless a lighter evaluated design holds the nominal check."""
    rec = recommended(evals)
    return rec[0] if rec and not margin_sensitive(evals) else None


def search_notes(evals: Sequence[Rankable]) -> tuple[str, ...]:
    if recommended(evals):
        return (PEAK_BAND_NOTE,)
    if any(e.feasible and not math.isfinite(e.rated_continuous_kw_per_kg) for e in evals):
        return (NOT_RATED_NOTE,)
    return ()


def search_candidates(req: Requirements, settings: SearchSettings, *,
                      bending_cap: bool = True) -> tuple[list, dict, dict[str, str]]:
    """The candidates `run_search` samples (deterministic for a seed): (candidates, sampling drops, pole sets
    dropped above the iron-frequency cap with their notes)."""
    dropped_sets, pole_sets = {}, []
    for ns, nr, m in settings.pole_sets:
        lim = frequency_limit(nr, req)
        if lim.status == "fail":
            dropped_sets[f"{ns}/{nr}"] = lim.note
        else:
            pole_sets.append((ns, nr, m))
    candidates, dropped = sample_candidates(req, settings.n_candidates, seed=settings.seed, pole_sets=pole_sets,
                                           materials=settings.materials, preset=settings.preset,
                                           stack_solve=settings.stack_solve, bending_cap=bending_cap,
                                           coil_polarity=settings.coil_polarity)
    return candidates, dropped, dropped_sets


def run_search(req: Requirements, settings: SearchSettings = SearchSettings(), *, solver: str = "ngsolve",
               workers: int | None = None, cache_dir=None,
               progress: Callable[[int, int], None] | None = None,
               point_progress: Callable[[int, int, int, int], None] | None = None,
               cancel: Callable[[], bool] | None = None,
               on_fields: "Callable[[str, ThermalFields], None] | None" = None,
               on_evaluation: Callable[[Evaluation, float], None] | None = None,
               done: Mapping[str, PriorEvaluation] | None = None,
               on_candidate: Callable[[Design], None] | None = None) -> SearchResult:
    """`progress(done, total)` after each stage-2 design; `point_progress(design, designs, points_done, points)`
    while each design's map is built; `on_evaluation(evaluation, seconds)` after each new evaluation. A design
    whose id is in `done` is not evaluated again: it counts toward the budget, the per-pole-set cap and the
    same-failure stop, and appears in none of `evaluations`, `progress` or `on_evaluation`. `on_candidate(design)`
    is called just before each new design is evaluated."""
    candidates, dropped, dropped_sets = search_candidates(req, settings)
    margin = settings.resolved_margin
    scored = [(c, stage1(req, c.design.machine, margin, settings.j_peak, settings.peak_cap))
              for c in candidates]
    target = settings.stack_target
    passing, limit_rejected = [], {}
    for c, s in scored:
        if not s.passes:
            continue
        checked = c.design.machine if target is None else at_stack(c.design.machine, lower_stack(c.design.machine, s, req, target))
        bad = [lim.name for lim in hard_limits(req, checked)
               if lim.status == "fail" or (lim.status == "not_run" and lim.name in SEARCH_REQUIRES_PASS)]
        for name in bad:
            limit_rejected[name] = limit_rejected.get(name, 0) + 1
        if not bad:
            passing.append((c, s))
    # Order only, nothing is dropped: likely designs first (the bound scaled by the measured share reaches the
    # required torque), each group lightest first, then round-robin over the pole sets.
    need = margin * req.peak_torque_nm
    queues: dict[tuple[int, int, int], list] = {}
    def order_mass(cs):
        # in stack mode the mass at the estimated solved stack, not at the top stack
        if target is None:
            return cs[1].mass.total
        m = cs[0].design.machine
        return active_mass(at_stack(m, stack_estimate(m, cs[1], req, target))).total

    for cs in sorted(passing, key=lambda cs: (BOUND_SHARE * cs[1].torque_upper < need, order_mass(cs))):
        m = cs[0].design.machine
        queues.setdefault((m.n_stator_poles, m.n_rotor_poles, m.n_phases), []).append(cs)
    budget = min(settings.shortlist, len(passing))
    evaluations: list[Evaluation] = []
    feasible_in = dict.fromkeys(queues, 0)
    cancelled, stopped, failures = False, "", {}
    n_done = 0
    while n_done < budget and not (cancelled or stopped):
        live = [k for k, q in queues.items() if q and (settings.per_pole_set is None or feasible_in[k] < settings.per_pole_set)]
        if not live:
            break
        # lightest head first within a round
        for key in sorted(live, key=lambda k: order_mass(queues[k][0])):
            if n_done == budget:
                break
            if cancel is not None and cancel():
                cancelled = True
                break
            candidate, stage = queues[key].pop(0)
            n_done += 1
            on_point = None if point_progress is None else (
                lambda d, t, i=n_done, n=budget: point_progress(i, n, d, t))
            prior = None if done is None else done.get(candidate.id)
            if prior is None:
                started = time.monotonic()
                if on_candidate is not None:
                    on_candidate(candidate.design)
                evaluation = evaluate_stage2(candidate, req, stage, grid=settings.grid, j_peak=settings.j_peak,
                                             j_limit=settings.j_limit, j_peak_max=settings.peak_cap,
                                             margin=margin, solver=solver, workers=workers, scan_workers=workers,
                                             cache_dir=cache_dir, progress=on_point, cancel=cancel,
                                             thermal=settings.thermal, n_speeds=settings.n_speeds, loss_only=settings.loss_only,
                                             stack_target=target, goals=settings.goals,
                                             fields_out=None if on_fields is None else (lambda f, c=candidate: on_fields(c.id, f)))
                if evaluation.status == "cancelled":
                    cancelled = True
                    break
                evaluations.append(evaluation)
                if on_evaluation is not None:
                    on_evaluation(evaluation, time.monotonic() - started)
                prior = PriorEvaluation(evaluation.status, evaluation.feasible, evaluation.error)
                if progress is not None:
                    progress(n_done, budget)
            if prior.feasible:
                feasible_in[key] += 1
            if prior.status not in ("ok", "no_winding"):
                failures[prior.status] = failures.get(prior.status, 0) + 1
                if failures[prior.status] == MAX_SAME_FAILURES:
                    stopped = (f"stopped after {MAX_SAME_FAILURES} evaluations failed with {prior.status}: "
                               f"{prior.error}")
                    break
    return SearchResult(req, len(candidates), dropped, len(scored) - len(passing), tuple(evaluations), cancelled, limit_rejected,
                        dropped_sets, stopped)
