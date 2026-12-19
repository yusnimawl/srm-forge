"""The study engine: the spec, the run keys, the JSON-lines output of a search with its finalist rating, and its reading back."""
from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import math
import os
import shutil
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Literal, NamedTuple, get_args

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

import srmcore
from srmcore.materials.library import available_materials
from srmcore.model.design import Design, RegionMaterials
from srmapp import __version__ as SRMAPP_VERSION
from srmapp.case import LIMIT_FIELDS, CaseInputs, evaluate_design, setup_document
from srmapp.cooling import CoolingSetup
from srmapp.goals import GoalSettings
from srmapp.pareto import pareto_mask
from srmapp.evaluate import MAP_MISSING, evaluate_stage2
from srmapp.pipeline import (PriorEvaluation, SearchResult, finalists, SearchSettings, margin_sensitive, recommendation, recommended,
                             run_search, search_candidates, search_notes)
from srmapp.sizing.stage1 import stage1
from srmapp.sizing.winding import DENSITY_MAX_TURNS, density_windings, wire_windings
from srmapp.stack import at_stack
from srmapp.requirements import Requirements
from srmapp.sizing.estimates import active_length
from srmapp.thermal import HOT_SPOT_ABOVE, NO_STROKE

MIN_FREE_BYTES = 60 * 2**30   # one finalist's strokes at the high end (42 GB) plus margin
LOW_DISK: list[int] = []   # free bytes when the last run_all stopped for a low disk (empty otherwise)


def stroke_files(cache_dir: Path) -> frozenset[Path]:
    """The finished stroke field files in the cache (a write in progress ends in .tmp.npz)."""
    return frozenset(p for p in (Path(cache_dir) / "strokes").glob("*.npz") if not p.name.endswith(".tmp.npz"))


def prune_strokes(cache_dir: Path, before: frozenset[Path]) -> int:
    """Delete the stroke files that are not in the snapshot `before`; return how many."""
    n = 0
    for p in stroke_files(cache_dir) - before:
        try:
            p.unlink()
            n += 1
        except FileNotFoundError:
            pass
    return n


SNAPSHOT = "strokes-before.json"


def take_snapshot(out_dir: Path, cache_dir: Path, item: str, keep_strokes: bool = False) -> frozenset[Path]:
    """The stroke files from before `item` started. A stopped item keeps its snapshot in OUT_DIR, so a resume still
    deletes the strokes the first attempt made. A snapshot of another item in the same cache means that item's line
    was written and the process ended before the prune: prune it now. A snapshot of another cache is dropped."""
    f, root = Path(out_dir) / SNAPSHOT, Path(cache_dir) / "strokes"
    if f.exists():
        saved = json.loads(f.read_text())
        if saved.get("cache") != str(Path(cache_dir).resolve()):
            _log.warning("%s was made for another cache dir; taking a new snapshot", f)
        else:
            old = frozenset(root / n for n in saved["files"])
            if saved["item"] == item:
                return old
            _log.warning("%s names %s, not %s; pruning for it first", f, saved["item"], item)
            if not keep_strokes:
                prune_strokes(cache_dir, old)
    before = stroke_files(cache_dir)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps({"item": item, "cache": str(Path(cache_dir).resolve()),
                               "files": sorted(p.name for p in before)}))
    os.replace(tmp, f)
    return before


def end_snapshot(out_dir: Path, cache_dir: Path, before: frozenset[Path], keep_strokes: bool) -> None:
    """After the item's line is written: delete its strokes (unless kept) and its snapshot file."""
    if not keep_strokes:
        prune_strokes(cache_dir, before)
    (Path(out_dir) / SNAPSHOT).unlink(missing_ok=True)


def disk_low(cache_dir: Path) -> int | None:
    """Free bytes on the cache disk when below MIN_FREE_BYTES, else None."""
    p = Path(cache_dir)
    while not p.exists() and p != p.parent:
        p = p.parent
    free = shutil.disk_usage(p).free
    return free if free < MIN_FREE_BYTES else None


DERIVED = ("peak_torque_nm", "base_speed_rpm", "max_speed_rpm", "cooling")   # set from the ratio and the cooling name
SETTING_KEYS = ("n_candidates", "shortlist", "preset", "per_pole_set", "n_speeds", "stack_solve", "rated_allowance",
                "j_limit", "coil_polarity")   # the seed comes from `seeds`; j_limit is the RMS cap in A/m²
STUDY_SETTING_KEYS = SETTING_KEYS + ("pole_sets", "materials")
NON_NUMERIC_REQUIREMENTS = ("wires", "cut_process", "insulation_class", "cooling", "bearing", "boost")   # the other `Requirements` fields are numbers
INT_SETTINGS = ("n_candidates", "shortlist", "per_pole_set", "n_speeds")
OPTIONAL_REQUIREMENTS = tuple(k for k, f in Requirements.model_fields.items() if type(None) in get_args(f.annotation))   # None means unset
OPTIONAL_SETTINGS = ("per_pole_set",)   # None: no cap


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


class SpeedSweep(BaseModel):
    """Top speed = wheel_rpm x ratio, base speed = top speed x base_share, one run per ratio."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    wheel_rpm: float = Field(gt=0)
    base_share: float = Field(gt=0, le=1)
    ratios: tuple[float, ...]

    @field_validator("ratios")
    @classmethod
    def _ratios(cls, v):
        if not v or any(r <= 0 for r in v):
            raise ValueError("ratios must be non-empty and positive")
        return v


MAGNETIC_J_LIMIT_MISSING = ("a magnetic-only study needs settings.j_limit (the RMS current-density cap that stands in "
                            "for heat); without it the search falls back to the wide 40 A/mm² screen")
SINGLE_PULSE_RATED = ("goals.single_pulse needs a magnetic-only study (rate false): the thermal rating keeps "
                      "continuous conduction")


class StudySpec(BaseModel):
    """What a study runs: requirements, the speed sweep (or one speed in `requirements`), the coolings and seeds,
    and the search settings. A rated study (`rate`, the default) is a loss-only search whose finalists are rated; a
    magnetic-only study (`rate` False) runs the search with no thermal number at all, and its finalists, spread over
    the Pareto front of the four goals, stay unrated. `goals` adds the stage-2 goal values and the stack sweep;
    `goals.single_pulse` (magnetic only) makes every stroke the search chooses a single pulse."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)
    requirements: dict
    speed: SpeedSweep | None = None
    coolings: dict[str, CoolingSetup]
    seeds: tuple[int, ...]
    settings: dict = {}
    margin: float | None = Field(None, ge=1.0, le=1.3)
    finalists: int = Field(5, ge=1, le=10)   # per (ratio, cooling); not part of the run hash
    preset_name: Literal["bike"] | None = None
    rate: bool = True                        # False: magnetic only, no thermal rating and no loss proxy
    goals: GoalSettings | None = None        # stage-2 goals and stack sweep; always set when `rate` is False

    @model_validator(mode="before")
    @classmethod
    def _magnetic_only_has_goals(cls, data):
        if isinstance(data, dict) and data.get("rate") is False and data.get("goals") is None:
            data = {**data, "goals": GoalSettings()}
        return data

    @model_validator(mode="after")
    def _magnetic_only_has_j_limit(self):
        if not self.rate and self.settings.get("j_limit") is None:
            raise ValueError(MAGNETIC_J_LIMIT_MISSING)
        return self

    @model_validator(mode="after")
    def _single_pulse_is_magnetic_only(self):
        if self.rate and self.goals is not None and self.goals.single_pulse:
            raise ValueError(SINGLE_PULSE_RATED)
        return self

    @model_validator(mode="after")
    def _requirements(self):
        keys = self.requirements
        bad = [k for k in keys if k not in Requirements.model_fields]
        if bad:
            raise ValueError(f"requirements keys not allowed: {sorted(bad)}")
        peak = keys.get("peak_power_w")
        if not isinstance(peak, (int, float)) or isinstance(peak, bool) or not peak > 0:
            raise ValueError("requirements needs a positive peak_power_w")
        for k, v in keys.items():
            if k not in NON_NUMERIC_REQUIREMENTS and not (v is None and k in OPTIONAL_REQUIREMENTS) and not _is_number(v):
                raise ValueError(f"requirements.{k} must be a finite number, not {v!r}")
        if self.speed is not None:
            bad = [k for k in keys if k in DERIVED]
            if bad:
                raise ValueError(f"requirements keys not allowed with a speed sweep: {sorted(bad)}")
        else:
            missing = [k for k in ("base_speed_rpm", "max_speed_rpm") if k not in keys]
            if missing:
                raise ValueError(f"requirements needs {missing} without a speed sweep")
            bad = [k for k in ("peak_torque_nm", "cooling") if k in keys]
            if bad:
                raise ValueError(f"requirements keys not allowed: {sorted(bad)}")
        for c in self.coolings:  # builds the Requirements, so a bad boost or bearing fails here
            requirements_for(self, 1.0, c)
        return self

    @field_validator("settings")
    @classmethod
    def _settings(cls, v):
        bad = [k for k in v if k not in STUDY_SETTING_KEYS]
        if bad:
            raise ValueError(f"settings keys not allowed: {sorted(bad)}")
        for k, v_ in v.items():
            ok = (type(v_) is int if k in INT_SETTINGS else isinstance(v_, str) if k == "preset"
                  else v_ in ("grouped", "alternating") if k == "coil_polarity" else isinstance(v_, bool) if k == "stack_solve"
                  else _is_number(v_) if k == "rated_allowance" else (_is_number(v_) and v_ > 0) if k == "j_limit" else True)
            if not ok and not (v_ is None and k in OPTIONAL_SETTINGS):
                want = ("an integer" if k in INT_SETTINGS else "text" if k == "preset"
                        else "'grouped' or 'alternating'" if k == "coil_polarity" else "true or false" if k == "stack_solve"
                        else "a positive number in A/m²" if k == "j_limit" else "a number")
                raise ValueError(f"settings.{k} must be {want}, not {v_!r}")
        if "materials" in v:
            m = v["materials"]
            if not isinstance(m, dict) or set(m) - set(RegionMaterials.model_fields):
                raise ValueError("settings.materials must be a dict of region names (stator, rotor, shaft, coil)")
            unknown = [x for x in m.values() if x not in available_materials()]
            if unknown:
                raise ValueError(f"settings.materials names unknown materials: {unknown}")
        if "pole_sets" in v:
            p = v["pole_sets"]
            if not isinstance(p, (list, tuple)) or not p or not all(
                    isinstance(t, (list, tuple)) and len(t) == 3 and all(type(n) is int for n in t) for t in p):
                raise ValueError("settings.pole_sets must be a non-empty list of [stator poles, rotor poles, phases]")
        return v

    @field_validator("margin")
    @classmethod
    def _margin(cls, v, info):
        if v is None or "settings" not in info.data:
            return v
        settings = info.data["settings"]
        if not settings.get("stack_solve"):
            raise ValueError("margin needs settings.stack_solve")
        try:
            resolved = _search_settings(settings, 0).resolved_margin
        except (TypeError, KeyError, ValueError) as e:
            raise ValueError(f"settings do not build: {e}") from e
        if v < resolved - 1e-9:
            raise ValueError(f"margin {v:.3f} is below the feasibility margin {resolved:.3f}")
        return v

    @field_validator("seeds")
    @classmethod
    def _seeds(cls, v):
        if not v:
            raise ValueError("seeds must be non-empty")
        return v

    @field_validator("coolings")
    @classmethod
    def _coolings(cls, v):
        if not v:
            raise ValueError("coolings must be non-empty")
        bad = [k for k in v if not re.fullmatch(r"[a-z0-9_]+", k)]
        if bad:
            raise ValueError(f"cooling names must match [a-z0-9_]+: {bad}")
        return v


class RunKey(NamedTuple):
    ratio: float
    cooling: str
    seed: int


def run_keys(spec: StudySpec) -> list[RunKey]:
    """Ratio, then seed, then cooling in spec order: the cooling changes only the rating, so the coolings of one
    design set run back to back and the later ones read the maps of the first from the cache. A study without a
    speed sweep has the one ratio 1.0."""
    ratios = spec.speed.ratios if spec.speed else (1.0,)
    return [RunKey(r, c, s) for r in ratios for s in spec.seeds for c in spec.coolings]


def design_key(line: dict) -> str:
    """The identity of a design line in the study routes: its run and its candidate id."""
    return f"{line['ratio']:g}-{line['cooling']}-{line['seed']}-{line['id']}"


def requirements_for(spec: StudySpec, ratio: float, cooling: str) -> Requirements:
    if spec.speed:
        top = spec.speed.wheel_rpm * ratio
        base = top * spec.speed.base_share
        speeds = {"base_speed_rpm": base, "max_speed_rpm": top}
    else:
        base = spec.requirements["base_speed_rpm"]
        speeds = {}
    peak_w = spec.requirements["peak_power_w"]
    return Requirements(**{**spec.requirements, **speeds, "peak_torque_nm": peak_w / (base * 2 * math.pi / 60),
                           "cooling": spec.coolings[cooling]})


def _search_settings(settings: dict, seed: int) -> SearchSettings:
    extra = {}
    if "materials" in settings:
        extra["materials"] = RegionMaterials(**settings["materials"])
    if "pole_sets" in settings:
        extra["pole_sets"] = tuple(tuple(p) for p in settings["pole_sets"])
    return SearchSettings(**{**settings, **extra, "thermal": False, "loss_only": True, "seed": seed})


def settings_for(spec: StudySpec, seed: int) -> SearchSettings:
    st = _search_settings(spec.settings, seed)
    if not spec.rate:
        st = replace(st, loss_only=False)
    if spec.goals is not None:
        st = replace(st, goals=spec.goals)
    # the margin sets the stack target only; a value equal to the default target leaves the settings (and the hash) as they were
    if spec.margin is not None and abs(spec.margin - st.stack_target) > 1e-9:
        st = replace(st, stack_target_override=spec.margin)
    return st


def run_hash(req: Requirements, settings: SearchSettings) -> str:
    h = hashlib.sha256()
    parts = [req.model_dump_json(), repr(settings), SRMAPP_VERSION, srmcore.__version__]
    if settings.stack_target_override is not None:
        parts.append(f"stack_target_override={settings.stack_target_override!r}")
    if settings.goals is not None:
        parts.append(f"goals={settings.goals!r}")
        if settings.goals.single_pulse:   # out of the repr, so a study without it keeps its hash
            parts.append("single_pulse=True")
    if settings.coil_polarity != "grouped":   # out of the repr, so a study without it keeps its hash
        parts.append(f"coil_polarity={settings.coil_polarity}")
    for part in parts:
        h.update(part.encode())
        h.update(b"\0")
    return h.hexdigest()


def _num(x):
    """A float for JSON: non-finite becomes None."""
    return float(x) if x is not None and math.isfinite(x) else None


def _key_fields(key: RunKey, rhash: str) -> dict:
    return dict(ratio=key.ratio, cooling=key.cooling, seed=key.seed, run_hash=rhash)


HEADROOM_K = 20.0   # a thermal headroom this large counts as 1 in the binding comparison


def binding(line: dict, req: Requirements, margin: float) -> str:
    """The limit closest to failing on a feasible design line, or the reason an infeasible one failed."""
    if not line["feasible"]:
        if line["failed_limits"]:
            return line["failed_limits"][0]
        if line["status"] != "ok":
            return "no winding" if line["status"] == "no_winding" else line["status"]
        if line.get("goals_reason"):
            return line["goals_reason"]
        if line["thermal_reason"] in (NO_STROKE, HOT_SPOT_ABOVE) and line.get("thermal_rpm") is not None:
            what = "no stroke" if line["thermal_reason"] == NO_STROKE else "hot spot"
            return f"{what} at {line['thermal_rpm']:.0f} r/min"
        ratios = {"torque": line["torque_ratio"], "power": line["power_ratio"]}
        low = min((k for k, v in ratios.items() if v is not None), key=ratios.get, default=None)
        if low is not None and ratios[low] < margin:
            return low
        for name, val, cap in (("OD", line["od_m"], req.max_outer_diameter_m),
                               ("length", line["length_m"], req.max_length_m),
                               ("mass", line["mass_kg"], req.max_mass_kg)):
            if val is not None and cap is not None and val > cap:
                return name
        return "infeasible"
    room = {}
    ratios = (("torque", line["torque_ratio"]), ("power", line["power_ratio"]))
    if line.get("torque_base_nm") is not None and line.get("power_top_w") is not None:   # stage-2 goals: coupled numbers
        ratios = (("torque", line["torque_base_nm"] / req.peak_torque_nm),
                  ("power", line["power_top_w"] / req.peak_power_w))
    for name, ratio in ratios:
        if ratio is not None:
            room[name] = ratio / margin - 1
    for name, val, cap in (("OD", line["od_m"], req.max_outer_diameter_m),
                           ("length", line["length_m"], req.max_length_m),
                           ("mass", line["mass_kg"], req.max_mass_kg)):
        if val is not None and cap is not None:
            room[name] = 1 - val / cap
    if line["kind"] == "rated" and line["thermal_headroom_k"] is not None:
        room["thermal"] = line["thermal_headroom_k"] / HEADROOM_K
    return min(room, key=room.get, default="")


SPRAY_ONLY_NOTE = ("spray-only: no direct stator cooling modelled (owner's final cooling sprays the stator too); "
                   "continuous rating is pessimistic")


GOAL_FIELDS = ("torque_base_nm", "power_top_w", "ripple_base", "ripple_top", "ripple", "ripple_uncoupled_base",
               "ripple_uncoupled_top", "ripple_uncoupled", "coupling_rel_base", "coupling_rel_top", "coupling_spread",
               "i_ripple_limited_a", "l_inc_min_h", "phases_on_base", "phases_on_top")


def goal_fields(g) -> dict:
    """The stage-2 goal fields of a design line from `Goals` (all None without goals)."""
    out = {f: None if g is None or getattr(g, f) is None else _num(getattr(g, f)) for f in GOAL_FIELDS}
    out.update(cross_section=None if g is None else g.cross_section, stack_index=None if g is None else g.stack_index,
               coupling_passes=None if g is None else g.coupling_passes,
               coupling_unsettled=None if g is None else bool(g.coupling_unsettled),
               coupling_from=None if g is None else (g.coupling_from or None),
               coupled_meets=None if g is None else g.coupled_meets, goals_reason=None if g is None else g.reason,
               single_pulse=None if g is None else bool(g.single_pulse))
    return out


def design_line(ev, key: RunKey, rhash: str, seconds: float, *, req: Requirements, margin: float,
                kind: str = "design", loss_only: bool = False, rank: int | None = None,
                magnetic_only: bool = False) -> dict:
    m = ev.design.machine
    env = ev.envelope
    check = ev.thermal_check
    w = ev.winding
    worst = ev.worst_check
    at_base = None if env is None else int(np.argmin(np.abs(env.speeds_rpm - req.base_speed_rpm)))
    line = dict(
        kind=kind, loss_only=loss_only, rank=rank, **_key_fields(key, rhash), id=ev.id, pole_set=f"{m.n_stator_poles}/{m.n_rotor_poles}",
        od_m=_num(m.stator_outer_diameter), stack_m=_num(m.stack_length), design=json.loads(ev.design.to_json()),
        status=ev.status, error=ev.error, feasible=bool(ev.feasible), mass_kg=_num(ev.mass_kg),
        rated_continuous_kw_per_kg=_num(ev.rated_continuous_kw_per_kg),
        rated_peak_kw_per_kg=_num(ev.rated_peak_kw_per_kg),
        nominal_continuous_kw_per_kg=_num(ev.nominal_continuous_kw_per_kg),
        nominal_peak_kw_per_kg=_num(ev.nominal_peak_kw_per_kg),
        worst_continuous_kw_per_kg=_num(ev.worst_continuous_kw_per_kg),
        worst_peak_kw_per_kg=_num(ev.worst_peak_kw_per_kg),
        worst_holds=None if worst is None else bool(worst.holds),
        boost_kw_per_kg=_num(ev.boost_kw_per_kg), boost_min_kw=_num(ev.boost_min_kw), boost_meets=ev.boost_meets,
        boost_binding=ev.boost_binding,
        cooling_note=SPRAY_ONLY_NOTE if req.cooling.jacket is None and req.cooling.end_spray is not None else "",
        thermal_headroom_k=_num(check.headroom_k) if check else None,
        worst_headroom_k=_num(worst.headroom_k) if worst else None,
        em_peak_kw_per_kg=_num(ev.em_peak_kw_per_kg), continuous_loss_w_per_kg=_num(ev.continuous_loss_w_per_kg),
        loss_points=[dict(rpm=_num(p.rpm), torque_nm=_num(p.torque_nm), copper_w=_num(p.copper_w),
                          iron_w=_num(p.iron_w), mechanical_w=_num(p.mechanical_w)) for p in ev.loss_points],
        nominal_holds=bool(ev.nominal_holds), hard_limit_failed=bool(ev.hard_limit_failed),
        thermal_reason=check.reason if check else "", thermal_which=check.which if check else "",
        failed_limits=[lim.name for lim in ev.limits if lim.status == "fail"],
        not_run_limits=[lim.name for lim in ev.limits if lim.status == "not_run"],
        winding=None if w is None else dict(turns=w.turns, paths=w.paths, current_a=_num(w.current)),
        torque_nm=None if env is None else _num(env.torque[at_base]),
        power_w=None if env is None else _num(env.power[-1]),
        torque_ratio=_num(ev.torque_ratio), power_ratio=_num(ev.power_ratio),
        length_m=_num(active_length(m)), thermal_rpm=_num(check.rpm) if check else None,
        srmapp_version=ev.srmapp_version, srmcore_version=ev.srmcore_version, seconds=_num(seconds),
        magnetic_only=magnetic_only, **goal_fields(getattr(ev, "goals", None)))
    return {**line, "binding": binding(line, req, margin)}


def summary_line(result: SearchResult, key: RunKey, rhash: str, skipped: int) -> dict:
    return dict(kind="run", **_key_fields(key, rhash), sampled=result.sampled, dropped=dict(result.dropped),
                stage1_rejected=result.stage1_rejected, limit_rejected=dict(result.limit_rejected),
                dropped_pole_sets=dict(result.dropped_pole_sets), stopped=result.stopped,
                evaluated=len(result.evaluations), skipped=skipped)


def derive_lines(source: list[dict], key: RunKey, rhash: str, req: Requirements, margin: float,
                 first_cooling: str, skip: frozenset = frozenset()) -> list[dict]:
    """The lines a search under `key.cooling` would write, from the design lines of the same (ratio, seed) searched
    under `first_cooling`: the loss-only evaluation does not depend on the cooling, so only the key fields, the
    cooling note and the binding change. Ids in `skip` are left out; `seconds` is 0."""
    note = SPRAY_ONLY_NOTE if req.cooling.jacket is None and req.cooling.end_spray is not None else ""
    out = []
    for d in source:
        if d["id"] in skip:
            continue
        line = {**d, **_key_fields(key, rhash), "cooling_note": note, "seconds": 0.0, "shared_from": first_cooling}
        out.append({**line, "binding": binding(line, req, margin)})
    return out


@dataclass(frozen=True)
class DesignLine:
    """A design line read back, with the attributes the winner rule ranks by."""
    feasible: bool
    mass_kg: float
    rated_continuous_kw_per_kg: float
    rated_peak_kw_per_kg: float
    nominal_holds: bool
    hard_limit_failed: bool
    data: dict
    em_peak_kw_per_kg: float = math.nan
    continuous_loss_w_per_kg: float = math.nan

    @classmethod
    def from_dict(cls, d: dict) -> "DesignLine":
        def f(k):
            v = d.get(k)
            return math.nan if v is None else float(v)
        return cls(bool(d["feasible"]), f("mass_kg"), f("rated_continuous_kw_per_kg"), f("rated_peak_kw_per_kg"),
                   bool(d["nominal_holds"]), bool(d["hard_limit_failed"]), d, f("em_peak_kw_per_kg"),
                   f("continuous_loss_w_per_kg"))


def read_lines(path) -> list[dict]:
    """The records of a JSON-lines file. Text after the last newline is a torn write and is dropped (`repair_tail`
    cuts the same text); a bad line that ends in a newline raises ValueError with its number."""
    path = Path(path)
    if not path.exists():
        return []
    lines = path.read_bytes().split(b"\n")
    lines.pop()     # text after the last newline: empty, or an unfinished line
    out = []
    for n, raw in enumerate(lines, 1):
        try:
            out.append(json.loads(raw))
        except ValueError as e:
            raise ValueError(f"{path}: bad JSON on line {n}: {e}") from e
    return out


def repair_tail(path) -> None:
    """Cut the file back to its last newline."""
    path = Path(path)
    if not path.exists():
        return
    data = path.read_bytes()
    keep = data[:data.rfind(b"\n") + 1]
    if len(keep) != len(data):
        with open(path, "r+b") as fh:
            fh.truncate(len(keep))


def append_line(path, line: dict) -> None:
    data = (json.dumps(line, allow_nan=False) + "\n").encode()
    with open(path, "ab") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


_log = logging.getLogger(__name__)
OUTPUT = "search.jsonl"
TRANSIENT_STATUSES = ("WorkerCrashed", "BrokenProcessPool", "MemoryError")   # the machine failed, not the design
MAX_RATING_ATTEMPTS = 3
VOLATILE_ROOT = Path("/tmp")    # a cache here is lost on reboot


def finalist_inputs(spec: StudySpec, line: dict) -> CaseInputs:
    """The case of a study line: its requirements and design, winding Auto, and the study's winding limits
    (margin, j_peak, j_limit, j_peak_max) where they differ from the search defaults, so the case chooses its winding
    under the same caps as the study (a magnetic-only study's j_limit in particular)."""
    st, default = settings_for(spec, line["seed"]), SearchSettings()
    limits = {k: v for k in LIMIT_FIELDS if (v := getattr(st, k)) is not None and v != getattr(default, k)}
    return CaseInputs(requirements=requirements_for(spec, line["ratio"], line["cooling"]),
                      design=Design.model_validate(line["design"]), winding="auto", **limits)


GOAL_AXES = (("mass_kg", False), ("torque_base_nm", True), ("power_top_w", True), ("ripple", False))


def _goal_values(x: DesignLine) -> list[float] | None:
    vals = [x.data.get(k) for k, _ in GOAL_AXES]
    if any(v is None or not math.isfinite(float(v)) for v in vals):
        return None
    return [float(v) for v in vals]


def pareto_finalists(designs: list[DesignLine], k: int) -> tuple[DesignLine, ...]:
    """Up to `k` finalists spread over the Pareto front of the four goals (mass lower, torque at base higher, power
    at top higher, ripple lower) of the feasible lines with all four finite, at most one per cross-section: the
    lightest, the most torque, the most power, the lowest ripple, the most balanced (the largest smallest score,
    each goal scored 0 at the front's worst and 1 at its best), then the front lines farthest (normalised
    Euclidean) from those already picked. Lines come in input order on ties."""
    ok = [(x, v) for x in designs if x.feasible and (v := _goal_values(x)) is not None]
    if not ok or k < 1:
        return ()
    vals = np.array([v for _, v in ok])
    front = [ok[i] for i in np.flatnonzero(pareto_mask(vals, [m for _, m in GOAL_AXES]))]
    fv = np.array([v for _, v in front])
    lo, hi = fv.min(axis=0), fv.max(axis=0)
    span = np.where(hi > lo, hi - lo, 1.0)
    score = np.where([m for _, m in GOAL_AXES], (fv - lo) / span, (hi - fv) / span)   # 1 best, 0 worst
    picked: list[int] = []
    sections: set = set()

    def section(i):
        d = front[i][0].data
        return d.get("cross_section") or d["id"]

    def take(order):
        for i in order:
            if i not in picked and section(i) not in sections:
                picked.append(i)
                sections.add(section(i))
                return

    for j in range(len(GOAL_AXES)):
        take(sorted(range(len(front)), key=lambda i: (-score[i, j], i)))
    take(sorted(range(len(front)), key=lambda i: (-score[i].min(), i)))
    while len(picked) < len(front):
        free = [i for i in range(len(front)) if i not in picked and section(i) not in sections]
        if not free:
            break
        dist = lambda i: min(float(np.linalg.norm(score[i] - score[p])) for p in picked)
        take(sorted(free, key=lambda i: (-dist(i), i)))
    return tuple(front[i][0] for i in picked[:k])


def pick_finalists(designs: list[DesignLine], k: int) -> tuple[DesignLine, ...]:
    """The finalists of one (ratio, cooling): the Pareto spread of the four goals for magnetic-only lines, else the
    stage-1 rule (`finalists`), which a rated study keeps with or without goals (a backfill never changes which of
    its finalists are rated). Either way at most one line per cross-section (`cross_section`, else `id`): the
    first in the rule's order."""
    if any(x.data.get("magnetic_only") for x in designs):
        return pareto_finalists(designs, k)
    out: list[DesignLine] = []
    seen: set = set()
    for x in finalists(designs, len(designs)):
        cs = x.data.get("cross_section") or x.data["id"]
        if cs not in seen and len(out) < k:
            seen.add(cs)
            out.append(x)
    return tuple(out)


def rate_finalists(spec: StudySpec, out_dir: Path, ratio: float, *, cache_dir: Path, workers: int | None,
                   stop: Callable[[], bool], keep_strokes: bool = False,
                   on_line: Callable[[dict], None] | None = None,
                   on_current: Callable[[dict | None, int, int], None] | None = None) -> bool:
    """Rate the finalists of each cooling of one ratio (seeds pooled, design lines deduplicated by id) that have no
    rated line yet, in rank order. A rated line is written only for a finished rating while `stop` is false. A
    transient failure (`TRANSIENT_STATUSES`) writes an `interrupted` line and the finalist is rated again on resume,
    at most `MAX_RATING_ATTEMPTS` times in all; any other failure is written as rated and not retried. False when
    `stop` ended it or the cache disk is low (`LOW_DISK`). The strokes a finalist's rating made are deleted once its
    line is written, unless `keep_strokes`."""
    path = Path(out_dir) / OUTPUT

    LOW_DISK.clear()
    if not spec.rate:   # magnetic only: the finalists stay unrated
        return True

    def prune(before):
        end_snapshot(out_dir, cache_dir, before, keep_strokes)

    def write(line):
        append_line(path, line)
        if on_line is not None:
            on_line(line)

    for cooling in spec.coolings:
        lines = [d for d in read_lines(path) if (d["ratio"], d["cooling"]) == (ratio, cooling)]
        designs: dict[str, DesignLine] = {}
        for d in lines:
            if d["kind"] == "design":
                designs.setdefault(d["id"], DesignLine.from_dict(d))
        done = {d["id"] for d in lines if d["kind"] == "rated"}
        interrupted = [d["id"] for d in lines if d["kind"] == "interrupted"]
        for rank, f in enumerate(pick_finalists(list(designs.values()), spec.finalists), 1):
            line = f.data
            if line["id"] in done:
                continue
            if (free := disk_low(cache_dir)) is not None:
                LOW_DISK.append(free)
                return False
            before = take_snapshot(out_dir, cache_dir, f"finalist:{line['id']}", keep_strokes)
            t0 = time.monotonic()
            ev = None
            if on_current is not None:
                on_current(line["design"], 0, 0)
            try:
                ev = evaluate_design(finalist_inputs(spec, line), case_id=line["id"], thermal=True,
                                     n_speeds=settings_for(spec, line["seed"]).n_speeds, workers=workers,
                                     cache_dir=cache_dir, cancel=stop,
                                     progress=None if on_current is None else (
                                         lambda i, n, d=line["design"]: on_current(d, i, n)))
                status, error = ev.status, ev.error
            except Exception as exc:  # one bad finalist must not stop the others (not BaseException)
                _log.exception("rating of finalist %s failed", line["id"])
                status, error = type(exc).__name__, str(exc)
            finally:
                if on_current is not None:
                    on_current(None, 0, 0)
            if stop() or (ev is not None and ev.status == "cancelled"):
                return False
            if ev is not None and status not in TRANSIENT_STATUSES:
                write(design_line(ev, RunKey(ratio, cooling, line["seed"]), line["run_hash"],
                                  time.monotonic() - t0, req=requirements_for(spec, ratio, cooling),
                                  margin=settings_for(spec, line["seed"]).resolved_margin,
                                  kind="rated", loss_only=True, rank=rank))
                _log.info("ratio %g %s: rated %s rank %d %s feasible=%s", ratio, cooling, line["id"], rank,
                          ev.status, ev.feasible)
                prune(before)
                continue
            nones = {k: None for k in ("rated_continuous_kw_per_kg", "rated_peak_kw_per_kg",
                                       "nominal_continuous_kw_per_kg", "nominal_peak_kw_per_kg", "winding")}
            tries = interrupted.count(line["id"]) + 1
            failed = {**line, **nones, "rank": rank, "status": status, "error": error, "feasible": False,
                      "seconds": _num(time.monotonic() - t0)}
            if status in TRANSIENT_STATUSES and tries < MAX_RATING_ATTEMPTS:
                write({**failed, "kind": "interrupted"})
                _log.warning("rating of finalist %s interrupted: %s", line["id"], status)
                _log.info("ratio %g %s: interrupted %s rank %d %s (attempt %d of %d); run again to rate it",
                          ratio, cooling, line["id"], rank, status, tries, MAX_RATING_ATTEMPTS)
                prune(before)
                continue
            if status in TRANSIENT_STATUSES:
                failed["error"] = f"{status} in {tries} attempts: {error}"
            write({**failed, "kind": "rated"})
            _log.info("ratio %g %s: rated %s rank %d %s", ratio, cooling, line["id"], rank, status)
            prune(before)
    return True


def _write_setup(path: Path, line: dict, spec: StudySpec) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(setup_document(finalist_inputs(spec, line)), indent=2) + "\n")
    os.replace(tmp, path)


def export_setups(spec: StudySpec, out_dir: Path) -> list[Path]:
    """Write OUT_DIR/setups/: a setup file per rated finalist (`r{ratio}-{cooling}-{rank}-{id}`) and one per
    (ratio, cooling) that has a winner (`r{ratio}-{cooling}-winner`). Raises ValueError when a line was written with
    another spec (its cooling or run_hash differs). Returns the paths written."""
    out_dir = Path(out_dir)
    target = out_dir / "setups"
    written: list[Path] = []
    lines = read_lines(out_dir / OUTPUT)
    for d in lines:
        if d["cooling"] not in spec.coolings or d["run_hash"] != run_hash(
                requirements_for(spec, d["ratio"], d["cooling"]), settings_for(spec, d["seed"])):
            raise ValueError(f"{out_dir / OUTPUT}: {d['kind']} line {d.get('id', '')!r} (ratio {d['ratio']:g}, "
                             f"{d['cooling']}, seed {d['seed']}) was not written with this spec")
    for (ratio, cooling), w in sorted(winners(lines, spec.finalists).items()):
        todo = [(f"r{ratio:g}-{cooling}-{f.data['rank']}-{f.data['id']}", f.data) for f in w.finalists]
        if w.winner is not None:
            todo.append((f"r{ratio:g}-{cooling}-winner", w.winner.data))
        for name, line in todo:
            target.mkdir(exist_ok=True)
            _write_setup(target / f"{name}.srm-setup.json", line, spec)
            written.append(target / f"{name}.srm-setup.json")
    return written


class RunHashMismatch(ValueError):
    """The output folder holds lines written with another spec, srmapp or srmcore."""


class StudyLocked(RuntimeError):
    """Another process holds the output folder."""


def check_run_hashes(spec: StudySpec, out_dir: Path) -> str | None:
    """The message for the first run whose lines carry another run_hash than this spec gives, or None."""
    path = Path(out_dir) / OUTPUT
    lines = read_lines(path)
    for key in run_keys(spec):
        rhash = run_hash(requirements_for(spec, key.ratio, key.cooling), settings_for(spec, key.seed))
        if any(d["run_hash"] != rhash for d in lines if (d["ratio"], d["cooling"], d["seed"]) == tuple(key)):
            return (f"{path}: run {tuple(key)} was written with another run_hash; "
                    "the spec, srmapp or srmcore changed, use a new OUT_DIR")
    return None


@contextmanager
def lock_folder(out_dir: Path):
    """Hold the exclusive lock of OUT_DIR/lock; StudyLocked when another process has it."""
    lock = open(Path(out_dir) / "lock", "w")
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise StudyLocked(f"another search holds {Path(out_dir) / 'lock'}") from None
        yield
    finally:
        lock.close()


def check_cache_dir(path: Path) -> Path:
    """The resolved cache dir; ValueError when it is under VOLATILE_ROOT."""
    p = Path(path).resolve()
    if p.is_relative_to(VOLATILE_ROOT):
        raise ValueError(f"cache dir {p} is under {VOLATILE_ROOT}; use a persistent path")
    return p


def _finish_ratio(spec, out_dir, ratio, cache_dir, workers, stop, keep_strokes=False, on_line=None, on_current=None) -> bool:
    """After the last run of a ratio: rate the finalists, then refresh the setup files."""
    if not rate_finalists(spec, out_dir, ratio, cache_dir=cache_dir, workers=workers, stop=stop,
                          keep_strokes=keep_strokes, on_line=on_line, on_current=on_current):
        return False
    export_setups(spec, out_dir)
    return True


def run_all(spec: StudySpec, out_dir: Path, *, cache_dir: Path, workers: int | None,
            stop: Callable[[], bool], keep_strokes: bool = False,
            on_line: Callable[[dict], None] | None = None,
            on_current: Callable[[dict | None, int, int], None] | None = None) -> bool:
    """Run every run key not yet summarised in OUT_DIR/search.jsonl. True when all keys have a summary line,
    False when `stop` ended the run or the cache disk is low (`LOW_DISK` holds the free bytes). The strokes of a
    run key or finalist are deleted once its lines are written, unless `keep_strokes`. A design line is written
    only for a design that finished while `stop` was false, so a resume evaluates exactly the designs an
    uninterrupted run would. `on_line(line)` follows every line appended; `on_current(design, points_done,
    points_total)` follows the map of the design or finalist being evaluated and gets None between them.
    RunHashMismatch when the folder holds lines of another run_hash. The loss-only search does not depend on the
    cooling, so it runs once per (ratio, seed), under the first cooling of the spec; the later coolings get its
    design lines and summary derived (`derive_lines`, `shared_from`), and only the finalist ratings run per cooling.
    A cooling the thermal model refuses shows at its finalist rating as "not thermally rated"."""
    path = Path(out_dir) / OUTPUT
    LOW_DISK.clear()
    if (msg := check_run_hashes(spec, out_dir)) is not None:
        raise RunHashMismatch(msg)
    lines = read_lines(path)
    keys = run_keys(spec)

    def write(line):
        append_line(path, line)
        if on_line is not None:
            on_line(line)

    for key in keys:
        req, settings = requirements_for(spec, key.ratio, key.cooling), settings_for(spec, key.seed)
        rhash = run_hash(req, settings)
        mine = [d for d in lines if (d["ratio"], d["cooling"], d["seed"]) == tuple(key)]
        if any(d["kind"] == "run" for d in mine):
            if key == [k for k in keys if k.ratio == key.ratio][-1] and not _finish_ratio(
                    spec, out_dir, key.ratio, cache_dir, workers, stop, keep_strokes, on_line, on_current):
                return False
            continue
        first = next(iter(spec.coolings))
        if key.cooling != first:
            if stop():
                return False
            margin = settings_for(spec, key.seed).resolved_margin
            src = [d for d in read_lines(path) if (d["ratio"], d["cooling"], d["seed"]) == (key.ratio, first, key.seed)]
            new = derive_lines([d for d in src if d["kind"] == "design"], key, rhash, req, margin, first,
                               frozenset(d["id"] for d in mine))
            for line in new:
                write(line)
            (run,) = [d for d in src if d["kind"] == "run"]
            write({**run, **_key_fields(key, rhash), "evaluated": len(new), "skipped": len(mine), "shared_from": first})
            if key == [k for k in keys if k.ratio == key.ratio][-1] and not _finish_ratio(
                    spec, out_dir, key.ratio, cache_dir, workers, stop, keep_strokes, on_line, on_current):
                return False
            continue
        prior = {d.get("cross_section") or d["id"]: PriorEvaluation(d["status"], d["feasible"], d["error"])
                 for d in mine if d["kind"] == "design" and not d.get("stack_index")}
        written = {d["id"] for d in mine}
        label = f"ratio {key.ratio:g} {key.cooling} seed {key.seed}"
        current: list[dict] = []

        def on_candidate(design, current=current):
            current[:] = [json.loads(design.to_json())]
            if on_current is not None:
                on_current(current[0], 0, 0)

        def on_points(i, n, done, total, current=current):
            if on_current is not None and current:
                on_current(current[0], done, total)

        def on_evaluation(ev, seconds, key=key, rhash=rhash, label=label, written=written):
            if on_current is not None:
                on_current(None, 0, 0)
            if stop():
                return
            # the swept stacks first and stack 0 last: a stack-0 line means its cross-section is complete
            for e, t in [(e, 0.0) for e in getattr(ev, "sweep", ())] + [(ev, seconds)]:
                if e.id in written:
                    continue
                write(design_line(e, key, rhash, t, req=requirements_for(spec, key.ratio, key.cooling),
                                  margin=settings_for(spec, key.seed).resolved_margin, loss_only=spec.rate,
                                  magnetic_only=not spec.rate))
                written.add(e.id)
            _log.info("%s: %s %s feasible=%s %.0f s", label, ev.id, ev.status, ev.feasible, seconds)

        if (free := disk_low(cache_dir)) is not None:
            LOW_DISK.append(free)
            return False
        before = take_snapshot(out_dir, cache_dir, f"search:{key.ratio:g}:{key.cooling}:{key.seed}", keep_strokes)
        result = run_search(req, settings, workers=workers, cache_dir=cache_dir, cancel=stop,
                            on_evaluation=on_evaluation, done=prior, on_candidate=on_candidate,
                            point_progress=on_points)
        if on_current is not None:
            on_current(None, 0, 0)
        if result.cancelled or stop():
            return False
        write(summary_line(result, key, rhash, skipped=len(prior)))
        _log.info("%s: done, %d new, %d skipped", label, len(result.evaluations), len(prior))
        end_snapshot(out_dir, cache_dir, before, keep_strokes)
        if key == [k for k in keys if k.ratio == key.ratio][-1] and not _finish_ratio(
                spec, out_dir, key.ratio, cache_dir, workers, stop, keep_strokes, on_line, on_current):
            return False
    return True


@dataclass(frozen=True)
class Backfill:
    """What `backfill` did: lines that got the goal fields, lines whose map is not in the cache, lines it left as
    they were for another reason (a failed or windingless line, a stored design that is not the candidate sampled
    again, an ambiguous wire-mode winding, a failed solve), and the count of skipped lines per reason."""
    filled: int
    missing: int
    skipped: int
    reasons: dict[str, int] = field(default_factory=dict)


BACKFILL_KINDS = ("design", "rated")


def needs_backfill(line: dict) -> bool:
    """A design or rated line written without the stage-2 goal fields."""
    return line.get("kind") in BACKFILL_KINDS and line.get("stack_index") is None and not line.get("backfilled")


def _winding_for(machine, req: Requirements, settings: SearchSettings, cap: float, w: dict):
    """The unlimited winding of `machine` with the line's turns and paths (the ripple rule lowers its current again
    to the line's), or None when there is none or, in wire mode, more than one."""
    if req.wire_mode:
        ws = [x for i in range(len(req.wires)) for x in wire_windings(machine, req, i, cap)]
    else:
        ws = density_windings(machine, req, settings.j_peak, DENSITY_MAX_TURNS, cap)
    match = [x for x in ws if (x.turns, x.paths) == (w["turns"], w["paths"])]
    return match[0] if len(match) == 1 else None


def backfill(spec: StudySpec, out_dir: Path, *, cache_dir: Path, workers: int | None, stop: Callable[[], bool],
             progress: Callable[[int, int], None] | None = None, solver: str = "ngsolve") -> Backfill:
    """Add the stage-2 goal fields to the design and rated lines of OUT_DIR/search.jsonl written without them. Each
    line's candidate is sampled again (deterministic for its run key), its map is taken from `cache_dir` without a
    solve (a miss leaves the line as it is), and the line's own winding at its own stack gets the goal values with
    its own coupled strokes at both goal points. The goal fields, `coupled_meets`, `backfilled` and a new `binding`
    are written into the line; `feasible` stays as the line's rule judged it. Lines with the same design, stack and
    winding (a later cooling, a rated line) share one computation. The file is rewritten once, at the end or at a
    stop, through a temporary file, under the folder lock. `progress(done, total)` follows the lines."""
    out_dir = Path(out_dir)
    path = out_dir / OUTPUT
    with lock_folder(out_dir):
        repair_tail(path)
        lines = read_lines(path)
        todo = [i for i, d in enumerate(lines) if needs_backfill(d)]
        filled = missing = skipped = 0
        reasons: dict[str, int] = {}

        def skip(reason):
            nonlocal skipped
            skipped += 1
            reasons[reason] = reasons.get(reason, 0) + 1
        memo: dict[tuple, dict | None | str] = {}
        sampled: dict[tuple, dict] = {}
        goals = GoalSettings(stacks=1, couple="all", single_pulse=spec.goals is not None and spec.goals.single_pulse)
        for n, i in enumerate(todo, 1):
            if stop():
                break
            d = lines[i]
            w = d.get("winding")
            if d.get("status") != "ok" or not w or d.get("stack_m") is None:
                skip("not ok" if d.get("status") != "ok" else "no winding or stack")
                continue
            key = (d["ratio"], d["seed"], d["id"], d["stack_m"], w["turns"], w["paths"], w["current_a"])
            if key not in memo:
                memo[key] = _backfill_one(spec, d, cache_dir=cache_dir, workers=workers, stop=stop, solver=solver,
                                          sampled=sampled, goals=goals)
            got = memo[key]
            if got == MAP_MISSING:
                missing += 1
            elif isinstance(got, str):
                skip(got)
            else:
                req = requirements_for(spec, d["ratio"], d["cooling"])
                merged = {**d, **got, "backfilled": True}
                merged["binding"] = binding(merged, req, settings_for(spec, d["seed"]).resolved_margin)
                lines[i] = merged
                filled += 1
            if progress is not None:
                progress(n, len(todo))
        if filled:
            tmp = path.with_name(path.name + ".tmp")
            with open(tmp, "wb") as fh:
                for d in lines:
                    fh.write((json.dumps(d, allow_nan=False) + "\n").encode())
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
    return Backfill(filled, missing, skipped, reasons)


def _version_tuple(v) -> tuple[int, ...]:
    """`"0.24.0"` as (0, 24, 0); () for a missing or unreadable version (older than any)."""
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return ()


def _backfill_one(spec: StudySpec, d: dict, *, cache_dir, workers, stop, solver, sampled, goals) -> dict | str:
    """The goal fields of one line, `MAP_MISSING`, or the reason it is skipped: the line's stored design must be
    the candidate sampled again at the line's stack, its winding must be found again with the line's current, and
    the evaluation must end ok (else its status)."""
    req = requirements_for(spec, d["ratio"], d["cooling"])
    st = settings_for(spec, d["seed"])
    # srmapp before 0.25.0 did not cut a stack-solve candidate to the bending limit: sample its lines as it did
    cap = _version_tuple(d.get("srmapp_version")) >= (0, 25, 0)
    run = (d["ratio"], d["seed"], cap)
    if run not in sampled:
        cands, _, _ = search_candidates(req, st, bending_cap=cap)
        sampled[run] = {c.id: c for c in cands}
    cand = sampled[run].get(d.get("cross_section") or d["id"])
    if cand is None:
        return "no candidate"
    expect = cand.design.model_copy(update={"machine": at_stack(cand.design.machine, d["stack_m"])})
    try:
        stored = Design.model_validate(d["design"]) if d.get("design") is not None else None
    except ValueError:
        stored = None
    if stored != expect:
        return "design differs"
    margin = st.resolved_margin
    stage = stage1(req, cand.design.machine, margin, st.j_peak, st.peak_cap)
    cap = stage.j_peak_max if st.peak_cap is None else st.peak_cap
    winding = _winding_for(at_stack(cand.design.machine, d["stack_m"]), req, st, cap, d["winding"])
    if winding is None:
        return "winding not found"
    ev = evaluate_stage2(cand, req, stage, grid=st.grid, j_peak=st.j_peak, j_limit=st.j_limit,
                         j_peak_max=st.peak_cap, margin=margin, solver=solver, workers=workers, scan_workers=workers,
                         cache_dir=cache_dir, cancel=stop, only=winding, thermal=False, stack_m=d["stack_m"],
                         goals=goals, map_cached_only=True)
    if ev.status != "ok" or ev.goals is None:
        return ev.status
    if ev.winding is None or not math.isclose(ev.winding.current, d["winding"]["current_a"], rel_tol=1e-9):
        return "winding current changed"
    out = goal_fields(ev.goals)
    out.update(cross_section=d.get("cross_section") or d["id"], stack_index=0)
    return out


@dataclass(frozen=True)
class Winner:
    """One (ratio, cooling) column of the report, the seeds pooled."""
    winner: DesignLine | None
    lightest: DesignLine | None
    margin_sensitive: tuple[DesignLine, ...]
    notes: tuple[str, ...]
    evaluated: int
    seeds_finished: tuple[int, ...]
    stopped: tuple[str, ...]
    finalists: tuple[DesignLine, ...] = ()     # the rated lines by rank (loss-only search)
    pending: bool = False                      # a possible finalist exists and not every finalist is rated yet
    no_finalists: bool = False                 # loss-only design lines exist, none is feasible, none is rated
    rated_of: tuple[int, int] = (0, 0)         # finalists rated, finalists expected (known with `finalists` given)


MAGNETIC_ONLY_NOTE = ("magnetic only: no thermal rating; the finalists are spread over the Pareto front of the "
                      "four goals and are not rated, so no winner")
FINALISTS_PENDING = "loss-only search: the finalists are not rated yet, so no winner"
NO_FINALISTS = "loss-only search: no feasible design, so no finalists and no winner"


RANK_KEYS = ("em_peak_kw_per_kg", "continuous_loss_w_per_kg")


def winners(lines: list[dict], finalists_wanted: int | None = None) -> dict[tuple[float, str], Winner]:
    """The winner rule of `SearchResult` over the designs of each (ratio, cooling), lines deduplicated by id (first
    kept). In a loss-only group the rule runs over the rated lines; with none, there is no winner. With
    `finalists_wanted` (`StudySpec.finalists`) a group with fewer rated lines than finalists is pending."""
    groups: dict[tuple[float, str], tuple[dict[str, DesignLine], dict[str, DesignLine], list[dict]]] = {}
    for d in lines:
        designs, rated, runs = groups.setdefault((d["ratio"], d["cooling"]), ({}, {}, []))
        if d["kind"] == "design":
            designs.setdefault(d["id"], DesignLine.from_dict(d))
        elif d["kind"] == "rated":
            rated.setdefault(d["id"], DesignLine.from_dict(d))
        elif d["kind"] == "run":
            runs.append(d)
    out = {}
    for key, (designs, rated, runs) in groups.items():
        if any(x.data.get("magnetic_only") for x in designs.values()):
            picks = pick_finalists(list(designs.values()), finalists_wanted or 5)
            fin = tuple(replace(x, data={**x.data, "rank": r}) for r, x in enumerate(picks, 1))
            out[key] = Winner(None, None, (), (MAGNETIC_ONLY_NOTE,), len(designs),
                              tuple(sorted({r["seed"] for r in runs})),
                              tuple(r["stopped"] for r in runs if r["stopped"]), fin)
            continue
        loss_only = any(x.data.get("loss_only") for x in designs.values())
        # the ranking values (EM peak, loss proxy) are those of the design line that chose the finalist
        fin = tuple(sorted((DesignLine.from_dict({**x.data, **{k: designs[i].data.get(k) for k in RANK_KEYS}})
                            if (i := x.data["id"]) in designs else x for x in rated.values()),
                           key=lambda x: x.data["rank"])) if loss_only else ()
        evs = list(fin if loss_only else designs.values())
        rec = recommended(evs)
        expected = len(pick_finalists(list(designs.values()), finalists_wanted or 1))
        possible = expected > 0
        short = finalists_wanted is not None and len(rated) < expected
        out[key] = Winner(recommendation(evs), rec[0] if rec else None, margin_sensitive(evs), search_notes(evs),
                          len(designs), tuple(sorted({r["seed"] for r in runs})),
                          tuple(r["stopped"] for r in runs if r["stopped"]), fin,
                          loss_only and possible and (not rated or short), loss_only and not possible and not rated,
                          (len(rated), expected) if loss_only and short else (0, 0))
    return out


def _cells(w: Winner) -> list[str]:
    d = w.winner.data if w.winner else None

    def get(fmt, key, scale=1.0):
        return fmt.format(d[key] * scale) if d and d.get(key) is not None else "-"

    return [f"{d['id']} (seed {d['seed']})" if d else "none", d["pole_set"] if d else "-",
            get("{:.1f}", "od_m", 1e3), get("{:.1f}", "stack_m", 1e3), get("{:.2f}", "mass_kg"),
            get("{:.2f}", "rated_continuous_kw_per_kg"), get("{:.2f}", "rated_peak_kw_per_kg"),
            get("{:.2f}", "worst_continuous_kw_per_kg"), get("{:.2f}", "worst_peak_kw_per_kg"),
            get("{:.2f}", "nominal_continuous_kw_per_kg"), get("{:.2f}", "nominal_peak_kw_per_kg"),
            get("{:.2f}", "em_peak_kw_per_kg"), get("{:.0f}", "continuous_loss_w_per_kg"),
            get("{:.1f}", "boost_min_kw"), get("{:.2f}", "boost_kw_per_kg"),
            "-" if not d or d.get("boost_meets") is None else "yes" if d["boost_meets"] else "no",
            (d.get("boost_binding") or "-") if d else "-",
            str(w.evaluated), ", ".join(map(str, w.seeds_finished)) or "-", "; ".join(w.stopped) or "-"]


ROWS = ("winner", "pole set", "OD mm", "stack mm", "mass kg", "rated continuous kW/kg", "rated peak kW/kg",
        "worst-case continuous kW/kg", "worst-case peak kW/kg", "nominal continuous kW/kg", "nominal peak kW/kg", "EM peak kW/kg", "continuous loss W/kg", "boost kW", "boost kW/kg", "meets boost power", "boost binding", "designs evaluated", "seeds finished", "stopped")


def format_report(ws: dict[tuple[float, str], Winner]) -> str:
    cooling_order = list(dict.fromkeys(c for _, c in ws))
    keys = sorted(ws, key=lambda k: (k[0], cooling_order.index(k[1])))
    cols = [_cells(ws[k]) for k in keys]
    head = [f"{r:g} / {c}" for r, c in keys]
    table = [[""] + head] + [[ROWS[i]] + [c[i] for c in cols] for i in range(len(ROWS))]
    widths = [max(len(row[j]) for row in table) for j in range(len(head) + 1)]
    out = ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in table]
    for k in keys:
        w = ws[k]
        if w.winner is None and w.margin_sensitive:
            out.append("")
            out.append(f"{k[0]:g} / {k[1]}: lighter designs fail only the rated set: "
                       + ", ".join(d.data["id"] for d in w.margin_sensitive)
                       + (f"; the lightest recommended design is {w.lightest.data['id']}" if w.lightest else ""))
    for k in keys:
        w = ws[k]
        if w.pending:
            text = f"loss-only search: {w.rated_of[0]} of {w.rated_of[1]} finalists rated" if w.rated_of[0] else FINALISTS_PENDING
            out.extend(["", f"{k[0]:g} / {k[1]}: {text}"])
        if w.no_finalists:
            out.extend(["", f"{k[0]:g} / {k[1]}: {NO_FINALISTS}"])
        for f in w.finalists:
            d = f.data

            def g(fmt, key):
                return fmt.format(d[key]) if d.get(key) is not None else "-"
            out.append(f"{k[0]:g} / {k[1]} #{d['rank']}: {d['id']} EM peak {g('{:.2f}', 'em_peak_kw_per_kg')} kW/kg, "
                       f"loss {g('{:.0f}', 'continuous_loss_w_per_kg')} W/kg, rated "
                       f"{g('{:.2f}', 'rated_continuous_kw_per_kg')} / {g('{:.2f}', 'rated_peak_kw_per_kg')} kW/kg, "
                       f"worst case {g('{:.2f}', 'worst_continuous_kw_per_kg')} / {g('{:.2f}', 'worst_peak_kw_per_kg')} kW/kg, "
                       f"feasible={d['feasible']}")
    notes = list(dict.fromkeys(n for w in ws.values() for n in w.notes))
    if notes:
        out.append("")
        out.extend(notes)
    return "\n".join(out)


def import_check(lines: list[dict]) -> dict:
    """The run hashes and versions of an imported folder, checked and not recomputed (the lines alone cannot rebuild
    the spec). Raises ValueError naming the line number for a line without its run key or hash, a run key with two
    hashes, or design and rated lines of more than one srmapp or srmcore version."""
    hashes: dict[str, str] = {}
    versions: dict[str, set] = {"srmapp_version": set(), "srmcore_version": set()}
    for n, d in enumerate(lines, 1):
        missing = [f for f in ("kind", "ratio", "cooling", "seed", "run_hash") if f not in d]
        if missing:
            raise ValueError(f"line {n}: missing {', '.join(missing)}")
        key = f"{d['ratio']:g}-{d['cooling']}-{d['seed']}"
        if hashes.setdefault(key, d["run_hash"]) != d["run_hash"]:
            raise ValueError(f"line {n}: run {key} carries two run_hash values")
        if d["kind"] in ("design", "rated"):
            for f, seen in versions.items():
                seen.add(d.get(f))
                if len(seen) > 1:
                    raise ValueError(f"line {n}: more than one {f} in the folder")
    return {"run_hashes": hashes, **{f: next(iter(s), None) for f, s in versions.items()}}
