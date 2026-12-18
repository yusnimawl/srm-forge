"""Candidate generator: Latin-hypercube samples of radial SRM geometries inside a bounded box (v0 spec §4.1). Turns are not sampled: every candidate carries REFERENCE_TURNS and stage 2 chooses the winding (v0a-2 spec §4)."""
import hashlib
import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.stats import qmc

from srmcore.materials.library import load_material
from srmcore.model.design import Design, MeshSettings, RadialSRMParams, RegionMaterials
from srmcore.model.errors import InputError
from srmcore.model.validator import require_valid
from srmcore.post.rotor_stress import pole_half_width
from srmcore.topology.radial import build_outline

from ..limits import bending_stack_top
from ..requirements import Requirements
from .estimates import active_length

# (stator poles, rotor poles, phases). About 57 % of the 16/12 samples (measured over 100 to 400 samples,
# 10JNEX900, mostly the pole arc) fall outside the stress model's range (12 rotor poles were swept at 3 phases) and are rejected with that reason.
POLE_SETS = ((6, 4, 3), (8, 6, 4), (12, 8, 3), (16, 12, 4), (24, 16, 3))
DEFAULT_MAX_OD = 0.35      # m
MIN_OD = 0.08              # m
_DIMS = 8
_TRIES_PER_DESIGN = 20     # sample budget per requested design before giving up on a pole set
REFERENCE_TURNS = 20      # every map is built at these turns; stage 2 chooses the winding
DEFAULT_LAMINATION = 0.35e-3   # m, when the stator material records no thickness
ROTOR_FILLET_SHARE = 0.05      # rotor root fillet radius / pole width at the root (owner, 2026-11-10)


@dataclass(frozen=True)
class Candidate:
    id: str
    design: Design


def _machine(u: np.ndarray, ns: int, nr: int, m: int, d_lo: float, d_hi: float, max_speed_rpm: float,
             materials: RegionMaterials, lamination: float, max_stack: float | None = None, stack_solve: bool = False) -> RadialSRMParams:
    d_o = d_lo + u[0] * (d_hi - d_lo)
    if stack_solve:   # the caller sets the top stack once the end windings are known; u[1] stays unused
        stack = 1.2 * d_o
    elif max_stack is None:
        stack = d_o * (0.25 + 0.95 * u[1])
    else:   # the stack range tops at the total-length limit (core spec section 11, 2026-11-26 item 11)
        hi = min(1.2 * d_o, max_stack)
        lo = min(0.25 * d_o, hi)
        stack = lo + u[1] * (hi - lo)
    d_r = d_o * (0.50 + 0.15 * u[2])
    gap = min(max(d_o / 400, 3e-4), 8e-4)
    limit = 2 * math.pi / (m * nr)              # Lawrenson self-starting limit on the pole arcs
    beta_s, beta_r = limit * (1.0 + 0.6 * u[3]), limit * (1.0 + 0.7 * u[4])
    w_s = 2 * (d_r / 2 + gap) * math.sin(beta_s / 2)
    w_r = d_r * math.sin(beta_r / 2)
    # The rotor yoke ratio starts at 0.55 because the stress model's box does (docs/r5-sources.md section 5).
    machine = RadialSRMParams(
        n_stator_poles=ns, n_rotor_poles=nr, n_phases=m,
        stator_outer_diameter=d_o, rotor_outer_diameter=d_r, air_gap=gap, stack_length=stack,
        shaft_diameter=d_r * (0.25 + 0.20 * u[7]),
        stator_pole_arc=beta_s, rotor_pole_arc=beta_r,
        stator_yoke_thickness=w_s * (0.5 + 0.4 * u[5]), rotor_yoke_thickness=w_r * (0.55 + 0.45 * u[6]),
        turns_per_pole=REFERENCE_TURNS, fill_factor=0.5, slot_liner_thickness=4e-4, coil_inner_clearance=1e-3,
        lamination_thickness=lamination, max_speed_rpm=max_speed_rpm, materials=materials)
    root = 2 * pole_half_width(machine, machine.rotor_yoke_outer_radius)
    return machine.model_copy(update={"rotor_fillet_radius": ROTOR_FILLET_SHARE * root})


def _stack_top(machine: RadialSRMParams, max_length: float | None) -> float:
    """Top of the stack range: 1.2 x outer diameter, or less so that stack plus both end windings stay within
    `max_length` (never above it by rounding). Zero or negative when the end windings alone reach it."""
    top = machine.stack_length
    if max_length is None:
        return top
    top = min(top, max_length - (active_length(machine) - machine.stack_length))
    while top > 0 and active_length(machine.model_copy(update={"stack_length": top})) > max_length:
        top = math.nextafter(top, 0.0)
    return top


def stack_top(machine: RadialSRMParams, max_length: float | None) -> float:
    """The longest stack a design of this cross-section may have: 1.2 x outer diameter, or less so that stack plus both
    end windings stay within `max_length` (the top of the stack range of `sample_candidates`; a stack-solve candidate
    is cut further to the bending limit)."""
    return _stack_top(machine.model_copy(update={"stack_length": 1.2 * machine.stator_outer_diameter}), max_length)


def sample_candidates(req: Requirements, n: int, *, seed: int = 0, pole_sets=POLE_SETS,
                      materials: RegionMaterials = RegionMaterials(),
                      preset: Literal["screening", "full"] = "full", stack_solve: bool = False,
                      bending_cap: bool = True,
                      coil_polarity: Literal["grouped", "alternating"] = "grouped") -> tuple[list[Candidate], dict[str, int]]:
    """About `n` valid designs, split evenly over `pole_sets`, built from `materials` with the stator
    material's lamination thickness, meshed at `preset`. Designs the validator or the topology fit
    check rejects are dropped and counted (a total length above `req.max_length_m` too, under "length"); a pole set that cannot yield its share simply contributes fewer,
    so the result may hold fewer than `n` designs. An empty `pole_sets` gives no candidates. With
    `req.max_length_m` set the stack range tops at it and every candidate's `active_length` is within it.
    With `stack_solve` no stack is sampled: every candidate carries the top of the range, min(1.2 x outer diameter,
    `req.max_length_m` minus both end windings, the longest stack that passes the bending limit
    (`limits.bending_stack_top`; ignored when no stack passes, and left out with `bending_cap` False, as srmapp
    before 0.25.0 sampled them)), and a lamination whose end windings alone reach the
    length limit counts under "length". Every candidate carries `coil_polarity`; "grouped" (the default) leaves the
    design JSON, and so every candidate id, as it was without the setting."""
    d_hi = req.max_outer_diameter_m or DEFAULT_MAX_OD
    lamination = load_material(materials.stator).thickness or DEFAULT_LAMINATION
    d_lo = min(MIN_OD, d_hi / 2)
    dropped = {"validator": 0, "fit": 0, "length": 0}
    if not pole_sets:
        return [], dropped
    base, extra = divmod(n, len(pole_sets))
    children = np.random.SeedSequence(seed).spawn(len(pole_sets))
    kept: list[Candidate] = []
    for index, (ns, nr, m) in enumerate(pole_sets):
        per_set = base + (index < extra)
        samples = qmc.LatinHypercube(d=_DIMS, seed=np.random.default_rng(children[index])).random(
            max(per_set, 1) * _TRIES_PER_DESIGN)
        taken = 0
        for u in samples:
            if taken == per_set:
                break
            try:
                machine = _machine(u, ns, nr, m, d_lo, d_hi, req.max_speed_rpm, materials, lamination, req.max_length_m,
                                   stack_solve)
                if coil_polarity != "grouped":
                    machine = machine.model_copy(update={"coil_polarity": coil_polarity})
                if stack_solve:
                    top = _stack_top(machine, req.max_length_m)
                    if top <= 0:
                        dropped["length"] += 1
                        continue
                    machine = machine.model_copy(update={"stack_length": top})
                design = Design(machine=machine, mesh=MeshSettings(preset=preset))
                require_valid(design)
            except InputError:
                dropped["validator"] += 1
                continue
            try:
                build_outline(machine)
            except InputError:
                dropped["fit"] += 1
                continue
            if stack_solve and bending_cap:
                # no longer than the bending limit allows (the outline does not depend on the stack); a design that
                # fails bending at any stack keeps the length top, and the search's limit check rejects it
                top = bending_stack_top(machine, req, machine.stack_length) or machine.stack_length
                if top != machine.stack_length:
                    machine = machine.model_copy(update={"stack_length": top})
                    design = Design(machine=machine, mesh=MeshSettings(preset=preset))
                    try:
                        require_valid(design)
                    except InputError:
                        dropped["validator"] += 1
                        continue
            if req.max_length_m is not None and not stack_solve and active_length(machine) > req.max_length_m:
                dropped["length"] += 1   # the end windings push the total above the limit
                continue
            kept.append(Candidate(hashlib.sha256(design.to_json().encode()).hexdigest()[:12], design))
            taken += 1
    return kept, dropped
