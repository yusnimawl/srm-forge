"""Bike search command: the spec file, the run keys, the JSON-lines output of a search and its reading back."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import logging
import math
import os
import shutil
import signal
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

import srmcore
from srmcore.model.design import Design
from srmapp import __version__ as SRMAPP_VERSION
from srmapp.case import CaseInputs, evaluate_design, setup_document
from srmapp.cooling import CoolingSetup
from srmapp.pipeline import (PriorEvaluation, SearchResult, finalists, SearchSettings, margin_sensitive, recommendation, recommended,
                             run_search, search_notes)
from srmapp.requirements import Requirements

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
SETTING_KEYS = ("n_candidates", "shortlist", "preset", "per_pole_set", "n_speeds", "stack_solve", "rated_allowance")   # the seed comes from `seeds`


class BikeSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    wheel_rpm: float = Field(gt=0)
    base_share: float = Field(gt=0, le=1)       # base speed / top speed
    requirements: dict
    ratios: tuple[float, ...]
    coolings: dict[str, CoolingSetup]
    seeds: tuple[int, ...]
    settings: dict = {}
    loss_only: bool = False         # no rating in the search; the finalists are rated after each ratio
    finalists: int = Field(5, ge=1, le=10)   # per (ratio, cooling); not part of the run hash

    @field_validator("requirements")
    @classmethod
    def _requirements(cls, v):
        bad = [k for k in v if k in DERIVED or k not in Requirements.model_fields]
        if bad:
            raise ValueError(f"requirements keys not allowed: {sorted(bad)}")
        return v

    @field_validator("settings")
    @classmethod
    def _settings(cls, v):
        bad = [k for k in v if k not in SETTING_KEYS]
        if bad:
            raise ValueError(f"settings keys not allowed: {sorted(bad)}")
        return v

    @model_validator(mode="after")
    def _no_grid_when_loss_only(self):
        if self.loss_only and "grid" in self.settings:
            raise ValueError("settings.grid is not allowed with loss_only: the finalist rating uses the default grid")
        return self

    @field_validator("ratios")
    @classmethod
    def _ratios(cls, v):
        if not v or any(r <= 0 for r in v):
            raise ValueError("ratios must be non-empty and positive")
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
        import re
        bad = [k for k in v if not re.fullmatch(r"[a-z0-9_]+", k)]
        if bad:
            raise ValueError(f"cooling names must match [a-z0-9_]+: {bad}")
        return v


class RunKey(NamedTuple):
    ratio: float
    cooling: str
    seed: int


def run_keys(spec: BikeSpec) -> list[RunKey]:
    """Ratio, then seed, then cooling in spec order: the cooling changes only the rating, so the coolings of one
    design set run back to back and the later ones read the maps of the first from the cache."""
    return [RunKey(r, c, s) for r in spec.ratios for s in spec.seeds for c in spec.coolings]


def requirements_for(spec: BikeSpec, ratio: float, cooling: str) -> Requirements:
    top = spec.wheel_rpm * ratio
    base = top * spec.base_share
    peak_w = spec.requirements["peak_power_w"]
    return Requirements(**{**spec.requirements, "peak_torque_nm": peak_w / (base * 2 * math.pi / 60),
                           "base_speed_rpm": base, "max_speed_rpm": top, "cooling": spec.coolings[cooling]})


def settings_for(spec: BikeSpec, seed: int) -> SearchSettings:
    extra = dict(thermal=False, loss_only=True) if spec.loss_only else {}
    return SearchSettings(**{**spec.settings, **extra, "seed": seed})


def run_hash(req: Requirements, settings: SearchSettings) -> str:
    h = hashlib.sha256()
    for part in (req.model_dump_json(), repr(settings), SRMAPP_VERSION, srmcore.__version__):
        h.update(part.encode())
        h.update(b"\0")
    return h.hexdigest()


def _num(x):
    """A float for JSON: non-finite becomes None."""
    return float(x) if x is not None and math.isfinite(x) else None


def _key_fields(key: RunKey, rhash: str) -> dict:
    return dict(ratio=key.ratio, cooling=key.cooling, seed=key.seed, run_hash=rhash)


def design_line(ev, key: RunKey, rhash: str, seconds: float, *, kind: str = "design", loss_only: bool = False,
                rank: int | None = None) -> dict:
    m = ev.design.machine
    check = ev.thermal_check
    w = ev.winding
    worst = ev.worst_check
    return dict(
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
        srmapp_version=ev.srmapp_version, srmcore_version=ev.srmcore_version, seconds=_num(seconds))


def summary_line(result: SearchResult, key: RunKey, rhash: str, skipped: int) -> dict:
    return dict(kind="run", **_key_fields(key, rhash), sampled=result.sampled, dropped=dict(result.dropped),
                stage1_rejected=result.stage1_rejected, limit_rejected=dict(result.limit_rejected),
                dropped_pole_sets=dict(result.dropped_pole_sets), stopped=result.stopped,
                evaluated=len(result.evaluations), skipped=skipped)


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


def finalist_inputs(spec: BikeSpec, line: dict) -> CaseInputs:
    return CaseInputs(requirements=requirements_for(spec, line["ratio"], line["cooling"]),
                      design=Design.model_validate(line["design"]), winding="auto")


def rate_finalists(spec: BikeSpec, out_dir: Path, ratio: float, *, cache_dir: Path, workers: int | None,
                   stop: Callable[[], bool], keep_strokes: bool = False) -> bool:
    """Rate the finalists of each cooling of one ratio (seeds pooled, design lines deduplicated by id) that have no
    rated line yet, in rank order. A rated line is written only for a finished rating while `stop` is false. A
    transient failure (`TRANSIENT_STATUSES`) writes an `interrupted` line and the finalist is rated again on resume,
    at most `MAX_RATING_ATTEMPTS` times in all; any other failure is written as rated and not retried. False when
    `stop` ended it or the cache disk is low (`LOW_DISK`). The strokes a finalist's rating made are deleted once its
    line is written, unless `keep_strokes`."""
    path = Path(out_dir) / OUTPUT

    LOW_DISK.clear()

    def prune(before):
        end_snapshot(out_dir, cache_dir, before, keep_strokes)

    for cooling in spec.coolings:
        lines = [d for d in read_lines(path) if (d["ratio"], d["cooling"]) == (ratio, cooling)]
        designs: dict[str, DesignLine] = {}
        for d in lines:
            if d["kind"] == "design":
                designs.setdefault(d["id"], DesignLine.from_dict(d))
        done = {d["id"] for d in lines if d["kind"] == "rated"}
        interrupted = [d["id"] for d in lines if d["kind"] == "interrupted"]
        for rank, f in enumerate(finalists(list(designs.values()), spec.finalists), 1):
            line = f.data
            if line["id"] in done:
                continue
            if (free := disk_low(cache_dir)) is not None:
                LOW_DISK.append(free)
                return False
            before = take_snapshot(out_dir, cache_dir, f"finalist:{line['id']}", keep_strokes)
            t0 = time.monotonic()
            ev = None
            try:
                ev = evaluate_design(finalist_inputs(spec, line), case_id=line["id"], thermal=True,
                                     n_speeds=settings_for(spec, line["seed"]).n_speeds, workers=workers,
                                     cache_dir=cache_dir, cancel=stop)
                status, error = ev.status, ev.error
            except Exception as exc:  # one bad finalist must not stop the others (not BaseException)
                _log.exception("rating of finalist %s failed", line["id"])
                status, error = type(exc).__name__, str(exc)
            if stop() or (ev is not None and ev.status == "cancelled"):
                return False
            if ev is not None and status not in TRANSIENT_STATUSES:
                append_line(path, design_line(ev, RunKey(ratio, cooling, line["seed"]), line["run_hash"],
                                              time.monotonic() - t0, kind="rated", loss_only=True, rank=rank))
                print(f"ratio {ratio:g} {cooling}: rated {line['id']} rank {rank} {ev.status} "
                      f"feasible={ev.feasible}", flush=True)
                prune(before)
                continue
            nones = {k: None for k in ("rated_continuous_kw_per_kg", "rated_peak_kw_per_kg",
                                       "nominal_continuous_kw_per_kg", "nominal_peak_kw_per_kg", "winding")}
            tries = interrupted.count(line["id"]) + 1
            failed = {**line, **nones, "rank": rank, "status": status, "error": error, "feasible": False,
                      "seconds": _num(time.monotonic() - t0)}
            if status in TRANSIENT_STATUSES and tries < MAX_RATING_ATTEMPTS:
                append_line(path, {**failed, "kind": "interrupted"})
                _log.warning("rating of finalist %s interrupted: %s", line["id"], status)
                print(f"ratio {ratio:g} {cooling}: interrupted {line['id']} rank {rank} {status} "
                      f"(attempt {tries} of {MAX_RATING_ATTEMPTS}); run again to rate it", flush=True)
                prune(before)
                continue
            if status in TRANSIENT_STATUSES:
                failed["error"] = f"{status} in {tries} attempts: {error}"
            append_line(path, {**failed, "kind": "rated"})
            print(f"ratio {ratio:g} {cooling}: rated {line['id']} rank {rank} {status}", flush=True)
            prune(before)
    return True


def _write_setup(path: Path, line: dict, spec: BikeSpec) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(setup_document(finalist_inputs(spec, line)), indent=2) + "\n")
    os.replace(tmp, path)


def export_setups(spec: BikeSpec, out_dir: Path) -> list[Path]:
    """Write OUT_DIR/setups/: a setup file per rated finalist (`r{ratio}-{cooling}-{rank}-{id}`) and one per
    (ratio, cooling) winner (`r{ratio}-{cooling}-winner`). A rated-mode search has the winner file only. Returns the
    paths written."""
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


def _finish_ratio(spec, out_dir, ratio, cache_dir, workers, stop, keep_strokes=False) -> bool:
    """After the last run of a ratio: rate the finalists (loss-only), then refresh the setup files."""
    if spec.loss_only and not rate_finalists(spec, out_dir, ratio, cache_dir=cache_dir, workers=workers, stop=stop,
                                             keep_strokes=keep_strokes):
        return False
    export_setups(spec, out_dir)
    return True


def run_all(spec: BikeSpec, out_dir: Path, *, cache_dir: Path, workers: int | None,
            stop: Callable[[], bool], keep_strokes: bool = False) -> bool:
    """Run every run key not yet summarised in OUT_DIR/search.jsonl. True when all keys have a summary line,
    False when `stop` ended the run or the cache disk is low (`LOW_DISK` holds the free bytes). The strokes of a
    run key or finalist are deleted once its lines are written, unless `keep_strokes`. A design line is written
    only for a design that finished while `stop` was false, so a resume evaluates exactly the designs an
    uninterrupted run would."""
    path = Path(out_dir) / OUTPUT
    LOW_DISK.clear()
    lines = read_lines(path)
    keys = run_keys(spec)
    for key in keys:
        req, settings = requirements_for(spec, key.ratio, key.cooling), settings_for(spec, key.seed)
        rhash = run_hash(req, settings)
        mine = [d for d in lines if (d["ratio"], d["cooling"], d["seed"]) == tuple(key)]
        if any(d["run_hash"] != rhash for d in mine):
            raise SystemExit(f"{path}: run {tuple(key)} was written with another run_hash; "
                             "the spec, srmapp or srmcore changed, use a new OUT_DIR")
        if any(d["kind"] == "run" for d in mine):
            if key == [k for k in keys if k.ratio == key.ratio][-1] and not _finish_ratio(
                    spec, out_dir, key.ratio, cache_dir, workers, stop, keep_strokes):
                return False
            continue
        prior = {d["id"]: PriorEvaluation(d["status"], d["feasible"], d["error"]) for d in mine}
        label = f"ratio {key.ratio:g} {key.cooling} seed {key.seed}"

        def on_evaluation(ev, seconds, key=key, rhash=rhash, label=label):
            if stop():
                return
            append_line(path, design_line(ev, key, rhash, seconds, loss_only=spec.loss_only))
            print(f"{label}: {ev.id} {ev.status} feasible={ev.feasible} {seconds:.0f} s", flush=True)

        if (free := disk_low(cache_dir)) is not None:
            LOW_DISK.append(free)
            return False
        before = take_snapshot(out_dir, cache_dir, f"search:{key.ratio:g}:{key.cooling}:{key.seed}", keep_strokes)
        result = run_search(req, settings, workers=workers, cache_dir=cache_dir, cancel=stop,
                            on_evaluation=on_evaluation, done=prior)
        if result.cancelled or stop():
            return False
        append_line(path, summary_line(result, key, rhash, skipped=len(prior)))
        print(f"{label}: done, {len(result.evaluations)} new, {len(prior)} skipped", flush=True)
        end_snapshot(out_dir, cache_dir, before, keep_strokes)
        if key == [k for k in keys if k.ratio == key.ratio][-1] and not _finish_ratio(
                spec, out_dir, key.ratio, cache_dir, workers, stop, keep_strokes):
            return False
    return True


def _run(args) -> None:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = (Path(args.cache_dir) if args.cache_dir else out_dir / "cache").resolve()
    if cache_dir.is_relative_to(VOLATILE_ROOT):
        raise SystemExit(f"cache dir {cache_dir} is under {VOLATILE_ROOT}; use a persistent path")
    spec = BikeSpec.model_validate_json(Path(args.spec).read_text())
    lock = open(out_dir / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit(f"another bike search holds {out_dir / 'lock'}") from None
    repair_tail(out_dir / OUTPUT)
    got: list[int] = []

    def handler(signum, frame):
        got.append(signum)

    old = {s: signal.signal(s, handler) for s in (signal.SIGTERM, signal.SIGINT)}
    try:
        finished = run_all(spec, out_dir, cache_dir=cache_dir, workers=args.workers, stop=lambda: bool(got),
                            keep_strokes=args.keep_strokes)
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        lock.close()
    if LOW_DISK:
        raise SystemExit(f"stopped: {LOW_DISK[0] // 2**30} GB free on {cache_dir}, below {MIN_FREE_BYTES // 2**30} GB; "
                         "free space and run again to resume") from None
    if not finished:
        raise SystemExit(128 + got[0])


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


FINALISTS_PENDING = "loss-only search: the finalists are not rated yet, so no winner"
NO_FINALISTS = "loss-only search: no feasible design, so no finalists and no winner"


RANK_KEYS = ("em_peak_kw_per_kg", "continuous_loss_w_per_kg")


def winners(lines: list[dict], finalists_wanted: int | None = None) -> dict[tuple[float, str], Winner]:
    """The winner rule of `SearchResult` over the designs of each (ratio, cooling), lines deduplicated by id (first
    kept). In a loss-only group the rule runs over the rated lines; with none, there is no winner. With
    `finalists_wanted` (`BikeSpec.finalists`) a group with fewer rated lines than finalists is pending."""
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
        loss_only = any(x.data.get("loss_only") for x in designs.values())
        # the ranking values (EM peak, loss proxy) are those of the design line that chose the finalist
        fin = tuple(sorted((DesignLine.from_dict({**x.data, **{k: designs[i].data.get(k) for k in RANK_KEYS}})
                            if (i := x.data["id"]) in designs else x for x in rated.values()),
                           key=lambda x: x.data["rank"])) if loss_only else ()
        evs = list(fin if loss_only else designs.values())
        rec = recommended(evs)
        expected = len(finalists(list(designs.values()), finalists_wanted or 1))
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
            str(w.evaluated), ", ".join(map(str, w.seeds_finished)) or "-", "; ".join(w.stopped) or "-"]


ROWS = ("winner", "pole set", "OD mm", "stack mm", "mass kg", "rated continuous kW/kg", "rated peak kW/kg",
        "worst-case continuous kW/kg", "worst-case peak kW/kg", "nominal continuous kW/kg", "nominal peak kW/kg", "EM peak kW/kg", "continuous loss W/kg", "designs evaluated", "seeds finished", "stopped")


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


def _report(args) -> None:
    lines = read_lines(Path(args.out_dir) / OUTPUT)
    spec = BikeSpec.model_validate_json(Path(args.spec).read_text()) if args.spec else None
    print(format_report(winners(lines, spec and spec.finalists)))


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser(prog="bike_search")
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run every ratio, seed and cooling of a spec file")
    r.add_argument("spec")
    r.add_argument("out_dir")
    r.add_argument("--cache-dir")
    r.add_argument("--workers", type=int)
    r.add_argument("--keep-strokes", action="store_true", help="keep the stroke field files (default: delete each run's; use a cache directory no other search or the web app uses)")
    p = sub.add_parser("report", help="print each ratio's winner side by side (read-only)")
    p.add_argument("out_dir")
    p.add_argument("--spec", help="the spec file; with it a loss-only column with fewer rated lines than finalists is pending")
    e = sub.add_parser("export", help="write the finalists and winners as setup files to OUT_DIR/setups (read-only on search.jsonl)")
    e.add_argument("spec")
    e.add_argument("out_dir")
    args = ap.parse_args(argv)
    if args.command == "export":
        export_setups(BikeSpec.model_validate_json(Path(args.spec).read_text()), Path(args.out_dir))
    else:
        (_run if args.command == "run" else _report)(args)


if __name__ == "__main__":
    main()
