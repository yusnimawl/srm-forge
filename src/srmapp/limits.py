"""Hard limits of a design: closed-form checks that decide feasibility in a search and in a case.
A `fail` makes a design infeasible. A `not_run` is a check that had no data; a search rejects it for the names in
`SEARCH_REQUIRES_PASS`, a case evaluation only notes it."""
import math
from dataclasses import dataclass
from typing import Literal

from srmcore.materials.library import load_material
from srmcore.model.design import RadialSRMParams
from srmcore.post.rotor_stress import OVERSPEED, SAFETY_FACTOR, rotor_stress

from .cooling import K_IRON_HI
from .mechanical import (BEARING_SPEED_RPM, CANDIDATE_PRELOAD, PRELOAD_SPEED_FACTOR, SPAN_NOTE, bearing_span,
                         first_bending_rpm)
from .sizing.estimates import active_length
from .requirements import Requirements

# A search never shortlists a design whose rotor stress or bending speed was not checked (neither is recoverable by a
# later step).
SEARCH_REQUIRES_PASS = ("rotor_stress", "bending")
BENDING_MARGIN = 1.3    # first bending speed over the top speed
BENDING_STACK_TOL = 1e-6   # relative tolerance of `bending_stack_top`
GAP_SHARE = 0.5         # largest air-gap closure at overspeed, as a share of the air gap


@dataclass(frozen=True)
class Limit:
    name: str
    status: Literal["pass", "fail", "not_run"]
    value: float | None     # the computed quantity (None when not run)
    limit: float | None     # what it is compared with
    note: str
    caveat: str = ""        # an assumption or placeholder behind the value; an evaluation notes it whatever the status


def rotor_limit(machine: RadialSRMParams, req: Requirements) -> Limit:
    """Rotor safety factor at the overspeed check (docs/r5-sources.md section 5) against `SAFETY_FACTOR`.
    `ok` below the factor, `kt_out_of_range` and `no_fillet` fail; no strength data and imported iron are not run."""
    rotor = load_material(machine.materials.rotor)
    s = rotor_stress(machine, rotor.density, rotor.mechanical, req.max_speed_rpm)
    rpm = f"{s.check_speed_rpm:,.0f}".replace(",", " ")
    if s.status == "ok":
        sf = s.safety_factor
        if sf >= SAFETY_FACTOR:
            return Limit("rotor_stress", "pass", sf, SAFETY_FACTOR,
                         f"rotor safety factor {sf:.2f}, at least {SAFETY_FACTOR:g}, at {rpm} r/min ({OVERSPEED:g} x top speed)")
        return Limit("rotor_stress", "fail", sf, SAFETY_FACTOR,
                     f"rotor safety factor {sf:.2f} below {SAFETY_FACTOR:g} at {rpm} r/min ({OVERSPEED:g} x top speed)")
    if s.status in ("kt_out_of_range", "no_fillet"):
        return Limit("rotor_stress", "fail", None, SAFETY_FACTOR, f"rotor stress not valid for this rotor: {s.note}")
    return Limit("rotor_stress", "not_run", None, SAFETY_FACTOR, f"rotor stress not checked: {s.note}")


def frequency_limit(n_rotor_poles: int, req: Requirements) -> Limit:
    """Top stator electrical frequency against the last frequency of the Kiyota iron-loss factor curve
    (`K_IRON_HI`); above it the loss factor is a held value, not a measurement."""
    f_max = K_IRON_HI[-1][0]
    f = n_rotor_poles * req.max_speed_rpm / 60
    if f <= f_max:
        return Limit("iron_frequency", "pass", f, f_max, f"stator electrical frequency {f:.0f} Hz at top speed")
    return Limit("iron_frequency", "fail", f, f_max,
                 f"stator electrical frequency {f:.0f} Hz at top speed, above {f_max:.0f} Hz (end of the iron-loss data)")


def bending_limit(machine: RadialSRMParams, req: Requirements) -> Limit:
    """First bending speed (`first_bending_rpm`) at least `BENDING_MARGIN` x the top speed; not run without shaft data."""
    bearing = req.bearing
    rpm = first_bending_rpm(machine, bearing)
    need = BENDING_MARGIN * req.max_speed_rpm
    if rpm is None:
        return Limit("bending", "not_run", None, need, "bending not checked: the shaft material has no Young's modulus")
    caveat = SPAN_NOTE if bearing.span_m is None else ""
    note = f"first bending speed {rpm:,.0f} r/min against {need:,.0f} r/min ({BENDING_MARGIN:g} x top speed)".replace(",", " ")
    if caveat:
        note += "; " + caveat
    span = bearing_span(machine, bearing)
    if span < active_length(machine):
        return Limit("bending", "fail", rpm, need, f"{note}; the bearing span {span * 1e3:.0f} mm is shorter than the "
                     f"stack with both end windings ({active_length(machine) * 1e3:.0f} mm)", caveat)
    return Limit("bending", "pass" if rpm >= need else "fail", rpm, need, note, caveat)


def bending_stack_top(machine: RadialSRMParams, req: Requirements, top: float) -> float:
    """The longest stack at most `top` whose bending limit does not fail. The first bending speed falls as the stack
    grows (a longer bearing span and a heavier rotor), so the passing stacks run from zero up to one longest stack:
    `top` itself when it passes or the check cannot run (no shaft data), 0.0 when no stack passes, else the boundary
    found by bisection to `BENDING_STACK_TOL` x `top`, on the passing side."""
    def passes(s: float) -> bool:
        return bending_limit(machine.model_copy(update={"stack_length": s}), req).status != "fail"
    if top <= 0 or passes(top):
        return top
    lo, hi = BENDING_STACK_TOL * top, top
    if not passes(lo):
        return 0.0
    while hi - lo > BENDING_STACK_TOL * top:
        mid = 0.5 * (lo + hi)
        if passes(mid):
            lo = mid
        else:
            hi = mid
    return lo


def bearing_limit(req: Requirements) -> Limit:
    """Overspeed x top speed against the catalogue limiting speed of the bearing candidate x the speed factor of its
    preload class (`CANDIDATE_PRELOAD`, `PRELOAD_SPEED_FACTOR`). Without a candidate the lowest of the three set limits
    for the lubrication is used, so the check holds for whichever one is ordered."""
    b = req.bearing
    idx = 0 if b.lubrication == "grease" else 1

    def set_limit(n: str) -> float:
        return BEARING_SPEED_RPM[n][idx] * PRELOAD_SPEED_FACTOR[CANDIDATE_PRELOAD[n]]
    name = b.candidate or min(BEARING_SPEED_RPM, key=set_limit)
    cat = BEARING_SPEED_RPM[name][idx]
    preload = CANDIDATE_PRELOAD[name]
    factor = PRELOAD_SPEED_FACTOR[preload]
    limit = cat * factor
    need = OVERSPEED * req.max_speed_rpm
    lube = "grease" if idx == 0 else "oil-air"
    def rpm(x: float) -> str:
        return f"{x:,.0f}".replace(",", " ")
    note = (f"{name} on {lube}: catalogue {rpm(cat)} r/min x set factor {factor:g} (preload {preload}) = "
            f"{rpm(limit)} r/min, against {rpm(need)} r/min ({OVERSPEED:g} x top speed)")
    if not b.candidate:
        note += "; no bearing is chosen, so this is the lowest of the three candidates"
    caveat = ""
    if name.startswith("NSK"):
        light = cat * PRELOAD_SPEED_FACTOR["A"] / OVERSPEED
        caveat = (f"provisional: the NSK set derating is not verified (no NSK set speed factor found, and the catalogue "
                  f"speed is not stated as single bearing or set), so the set is checked at medium preload (code M) with "
                  f"the SKF moderate factor {factor:g}; top speed at most {rpm(limit / OVERSPEED)} r/min, or "
                  f"{rpm(light)} r/min if the set is ordered at extra-light preload (EL)")
        note += "; " + caveat
    return Limit("bearing_speed", "pass" if need <= limit else "fail", need, limit, note, caveat)


def hard_limits(req: Requirements, machine: RadialSRMParams) -> tuple[Limit, ...]:
    return (rotor_limit(machine, req), frequency_limit(machine.n_rotor_poles, req), bending_limit(machine, req), bearing_limit(req))


def gap_limit(machine: RadialSRMParams, rating) -> Limit:
    """Larger gap closure of the continuous and peak overspeed cases (`Rating.gap`) against `GAP_SHARE` x the air gap.
    Without expansion data the closure is None: with one material for stator and rotor, the rotor not hotter than the
    bore and the bore at or above 20 degC in both cases at every rated speed, the thermal part opens the gap (the bore radius exceeds the tip
    radius), so the centrifugal part alone is an upper bound and is checked; otherwise the check is not run. A rated speed
    without a finite steady or peak temperature is not covered: the check then fails only when a known closure is already
    above the limit, and is otherwise `not_run` with the known worst as its value, never `pass`."""
    limit = GAP_SHARE * machine.air_gap
    cases = [] if rating is None else [rating.gap.get(k) for k in ("continuous_overspeed", "peak_overspeed")]
    if not cases or None in cases:
        return Limit("gap_closure", "not_run", None, limit, "gap closure not checked: no rating" if rating is None
                     else "gap closure not checked: the rating has no gap closure")
    what = "gap closure"
    sets = rating.worst or rating.rated
    missing = [s.rpm for s in sets if not all(math.isfinite(t) for t in (s.rotor_c, s.bore_c, s.rotor_peak_c, s.bore_peak_c))]
    if any(c.closure is None for c in cases):
        same = machine.materials.stator == machine.materials.rotor
        # The thermal part must open the gap at every rated speed, not only the last: the rotor may reach overspeed
        # from the hottest state of any of them.
        seen = [s for s in sets if s.rpm not in missing]
        if not (same and seen and all(s.rotor_c <= s.bore_c and s.rotor_peak_c <= s.bore_peak_c
                                      and min(s.bore_c, s.bore_peak_c) >= 20.0 for s in seen)):
            return Limit("gap_closure", "not_run", None, limit,
                         "gap closure not checked: no thermal expansion data for the stator and rotor materials")
        values = [c.centrifugal for c in cases]
        what = "centrifugal gap closure (thermal part not run: the rotor is not hotter than the bore, so it opens the gap)"
    else:
        values = [c.closure for c in cases]
    caveat = ""
    if all(c.closure is not None for c in cases):
        graded = {load_material(n).thermal for n in (machine.materials.stator, machine.materials.rotor)} - {None}
        if any(t.confidence == "C" for t in graded):
            caveat = "expansion coefficient is not measured (grade C data or an assumed value)"
    known = [v for v in values if math.isfinite(v)]
    if missing or len(known) < len(values):
        # A speed without a steady state was left out of the hottest-set choice, so the closure is a lower bound:
        # a known value above the limit fails, otherwise the coverage is incomplete and nothing passes.
        speeds = ", ".join(f"{r:.0f}" for r in missing) or "unknown"
        if known and max(known) > limit:
            worst = max(known)
            return Limit("gap_closure", "fail", worst, limit,
                         f"{what} {worst * 1e3:.3f} mm at overspeed against {limit * 1e3:.3f} mm ({GAP_SHARE:g} x air gap), "
                         f"already above the limit with speeds left out (no steady state at {speeds} r/min)"
                         + (f"; {caveat}" if caveat else ""), caveat)
        worst = max(known) if known else None
        shown = "no closure known" if worst is None else f"{worst * 1e3:.3f} mm known so far"
        return Limit("gap_closure", "not_run", worst, limit,
                     f"gap closure incomplete: no steady state at {speeds} r/min, so those speeds are not covered; "
                     f"{shown} against {limit * 1e3:.3f} mm ({GAP_SHARE:g} x air gap)" + (f"; {caveat}" if caveat else ""),
                     caveat)
    worst = max(values)
    note = f"{what} {worst * 1e3:.3f} mm at overspeed against {limit * 1e3:.3f} mm ({GAP_SHARE:g} x air gap)"
    if caveat:
        note += "; " + caveat
    return Limit("gap_closure", "pass" if worst <= limit else "fail", worst, limit, note, caveat)
