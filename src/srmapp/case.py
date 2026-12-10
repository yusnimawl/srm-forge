"""Inputs of one case: a design, its requirements and how it is wound and judged."""
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from srmcore.maps import EmValidation, build_map, em_validate
from srmcore.maps.dataset import provenance, provenance_hash
from srmcore.maps.grids import GRID_SIZES, aligned_angle, angle_grid, current_grid
from srmcore.mesh.settings import resolve_mesh_settings
from srmcore.model.design import Design, MeshSettings
from srmcore.solvers.factory import make_solver

from .evaluate import Evaluation, StageTwoGrid, evaluate_stage2
from .pipeline import SearchSettings
from .requirements import Requirements
from .sizing.generator import REFERENCE_TURNS, Candidate
from .sizing.stage1 import Stage1, stage1
from .sizing.winding import Winding, fixed_winding


LIMIT_FIELDS = ("margin", "j_peak", "j_limit", "j_peak_max")   # optional SearchSettings limits a case may set


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FixedWinding(_Frozen):
    turns: int = Field(ge=1, le=2000)
    strands: int = Field(1, ge=1, le=200)
    paths: int = Field(1, ge=1)
    wire: int | None = Field(None, ge=0)        # index into Requirements.wires; None in density mode


class CaseInputs(_Frozen):
    requirements: Requirements
    design: Design
    winding: Literal["auto"] | FixedWinding = "auto"
    margin: float | None = Field(None, gt=0)
    j_peak: float | None = Field(None, gt=0)
    j_limit: float | None = Field(None, gt=0)
    j_peak_max: float | None = Field(None, gt=0)

    @field_validator("design")
    @classmethod
    def _preset(cls, design: Design) -> Design:
        if design.mesh.preset not in ("screening", "full"):
            raise ValueError(f"mesh preset must be 'screening' or 'full', got {design.mesh.preset!r}")
        return design

    def search_settings(self) -> SearchSettings:
        """The search settings these inputs imply; unset limits keep the search defaults."""
        optional = {k: v for k in LIMIT_FIELDS if (v := getattr(self, k)) is not None}
        return SearchSettings(materials=self.design.machine.materials, preset=self.design.mesh.preset, **optional)


def reference_design(inputs: CaseInputs) -> Design:
    """The design whose map serves every winding: `inputs.design` at REFERENCE_TURNS."""
    machine = inputs.design.machine.model_copy(update={"turns_per_pole": REFERENCE_TURNS})
    return inputs.design.model_copy(update={"machine": machine})


def _fixed(inputs: CaseInputs) -> Winding | None:
    """The user's winding, or None in Auto mode."""
    w = inputs.winding
    if w == "auto":
        return None
    return fixed_winding(inputs.design.machine, inputs.requirements, w.turns, w.strands, w.paths, w.wire,
                         inputs.search_settings().j_peak, inputs.search_settings().peak_cap)


def map_request(inputs: CaseInputs) -> tuple[Design, float, Stage1]:
    """The reference design, the map's I_max at its turns and stage 1. A fixed winding's ampere-turns widen the
    range when it lies beyond what the search would allow. Raises ValueError when no winding fits (I_max 0)."""
    design = reference_design(inputs)
    s = inputs.search_settings()
    stage = stage1(inputs.requirements, design.machine, s.resolved_margin, s.j_peak, s.peak_cap)
    mmf = stage.mmf
    if (fixed := _fixed(inputs)) is not None:
        mmf = max(mmf, fixed.turns * fixed.coil_current)
    i_map = mmf / REFERENCE_TURNS
    if i_map <= 0:
        raise ValueError(stage.reason or "no winding fits")
    return design, i_map, stage


def evaluate_design(inputs: CaseInputs, *, case_id: str = "case", grid: StageTwoGrid = StageTwoGrid(),
                    solver: str = "ngsolve", workers: int | None = None, cache_dir=None, progress=None,
                    cancel=None, on_scan=None, scan_progress=None, thermal: bool = True, n_speeds: int = 6,
                    thermal_progress=None, fields_out=None) -> Evaluation:
    """Stage 2 on this one design. A stage-1 rejection is a note ("stage 1: <reason>"), not a stop.
    `on_scan()` is called when the map is complete and the winding choice begins; `scan_progress(done, total)`
    follows the winding scan, which runs on `workers` processes."""
    design, i_map, stage = map_request(inputs)
    s = inputs.search_settings()
    e = evaluate_stage2(Candidate(case_id, design), inputs.requirements, stage, grid=grid, j_peak=s.j_peak,
                        j_limit=s.j_limit, j_peak_max=s.peak_cap, margin=s.resolved_margin, solver=solver,
                        workers=workers, cache_dir=cache_dir, progress=progress, cancel=cancel,
                        only=_fixed(inputs), i_map=i_map, on_scan=on_scan, scan_workers=workers,
                        scan_progress=scan_progress, thermal=thermal, n_speeds=n_speeds,
                        thermal_progress=thermal_progress, rate_failed=True, fields_out=fields_out)
    if stage.passes:
        return e
    note = f"stage 1: {stage.reason}"
    return replace(e, error=f"{note}; {e.error}" if e.error else note)


def validate_case(inputs: CaseInputs, *, solver: str = "ngsolve", workers: int | None = None,
                  cache_dir=None, on_checks: Callable[[], None] | None = None) -> EmValidation:
    """EM validation of the reference design's map (served from `cache_dir` after an evaluation).
    `on_checks()` is called once the map is built and the checks start."""
    design, i_map, _ = map_request(inputs)
    result = build_map(design, i_map, solver=solver, workers=workers, cache_dir=cache_dir)
    if on_checks is not None:
        on_checks()
    return em_validate(design, result, solver=solver, workers=workers)


def map_key(inputs: CaseInputs, *, solver: str = "ngsolve") -> str:
    """The provenance hash of the map `evaluate_design` builds. Mirrors the grids and provenance that
    `srmcore.maps.api.build_map` computes for a default grid and phase A."""
    design, i_map, _ = map_request(inputs)
    aligned = aligned_angle(design.machine, "A")
    n_angles, n_currents = GRID_SIZES[design.mesh.preset]
    divisions = resolve_mesh_settings(design.machine, design.mesh).band_divisions
    angles = angle_grid(design.machine, divisions, n_angles, aligned=aligned)
    return provenance_hash(provenance(design, angles, current_grid(i_map, n_currents), "A", make_solver(solver)))


def map_cache_hit(inputs: CaseInputs, cache_dir, *, solver: str = "ngsolve") -> bool:
    """Whether `evaluate_design` finds its map in `cache_dir`."""
    return Path(cache_dir, f"map_{map_key(inputs, solver=solver)}.h5").exists()


def setup_document(inputs: CaseInputs) -> dict:
    """The JSON of a version-1 `srm-setup` file for a case's inputs, without a `search` section; the web export of
    a case returns the same document."""
    mesh = inputs.design.mesh
    if mesh != MeshSettings(preset=mesh.preset):
        raise ValueError("the design's mesh settings hold more than the preset: a setup file cannot carry them")
    machine, req = inputs.design.machine, inputs.requirements
    fixed = None if inputs.winding == "auto" else inputs.winding
    return {
        "schema": "srm-setup", "version": 1, "requirements": req.model_dump(mode="json"),
        "geometry": {"machine": machine.model_dump(mode="json", exclude={"materials"}), "preset": mesh.preset},
        "materials": machine.materials.model_dump(mode="json"),
        "winding": {"mode": "auto" if fixed is None else "fixed",
                    "fixed": None if fixed is None else fixed.model_dump(mode="json"),
                    **{k: getattr(inputs, k) for k in LIMIT_FIELDS}},
        "drive": {"bus_voltage_v": req.bus_voltage_v, "phase_current_a": req.phase_current_a}}
