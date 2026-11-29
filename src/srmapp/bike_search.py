"""Bike search command: the spec file, the run keys, the JSON-lines output of a search and its reading back."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import logging
import math
import os
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

import srmcore
from srmapp import __version__ as SRMAPP_VERSION
from srmapp.cooling import CoolingSetup
from srmapp.pipeline import PriorEvaluation, SearchResult, SearchSettings, run_search
from srmapp.requirements import Requirements

DERIVED = ("peak_torque_nm", "base_speed_rpm", "max_speed_rpm", "cooling")   # set from the ratio and the cooling name
SETTING_KEYS = ("n_candidates", "shortlist", "preset", "per_pole_set", "n_speeds")   # the seed comes from `seeds`


class BikeSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    wheel_rpm: float = Field(gt=0)
    base_share: float = Field(gt=0, le=1)       # base speed / top speed
    requirements: dict
    ratios: tuple[float, ...]
    coolings: dict[str, CoolingSetup]
    seeds: tuple[int, ...]
    settings: dict = {}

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
    return SearchSettings(**{**spec.settings, "seed": seed})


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


def design_line(ev, key: RunKey, rhash: str, seconds: float) -> dict:
    m = ev.design.machine
    check = ev.thermal_check
    w = ev.winding
    return dict(
        kind="design", **_key_fields(key, rhash), id=ev.id, pole_set=f"{m.n_stator_poles}/{m.n_rotor_poles}",
        od_m=_num(m.stator_outer_diameter), stack_m=_num(m.stack_length), design=json.loads(ev.design.to_json()),
        status=ev.status, error=ev.error, feasible=bool(ev.feasible), mass_kg=_num(ev.mass_kg),
        rated_continuous_kw_per_kg=_num(ev.rated_continuous_kw_per_kg),
        rated_peak_kw_per_kg=_num(ev.rated_peak_kw_per_kg),
        nominal_continuous_kw_per_kg=_num(ev.nominal_continuous_kw_per_kg),
        nominal_peak_kw_per_kg=_num(ev.nominal_peak_kw_per_kg),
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

    @classmethod
    def from_dict(cls, d: dict) -> "DesignLine":
        def f(k):
            v = d[k]
            return math.nan if v is None else float(v)
        return cls(bool(d["feasible"]), f("mass_kg"), f("rated_continuous_kw_per_kg"), f("rated_peak_kw_per_kg"),
                   bool(d["nominal_holds"]), bool(d["hard_limit_failed"]), d)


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


OUTPUT = "search.jsonl"
VOLATILE_ROOT = Path("/tmp")    # a cache here is lost on reboot


def run_all(spec: BikeSpec, out_dir: Path, *, cache_dir: Path, workers: int | None,
            stop: Callable[[], bool]) -> bool:
    """Run every run key not yet summarised in OUT_DIR/search.jsonl. True when all keys have a summary line,
    False when `stop` ended the run. A design line is written only for a design that finished while `stop` was
    false, so a resume evaluates exactly the designs an uninterrupted run would."""
    path = Path(out_dir) / OUTPUT
    lines = read_lines(path)
    for key in run_keys(spec):
        req, settings = requirements_for(spec, key.ratio, key.cooling), settings_for(spec, key.seed)
        rhash = run_hash(req, settings)
        mine = [d for d in lines if (d["ratio"], d["cooling"], d["seed"]) == tuple(key)]
        if any(d["run_hash"] != rhash for d in mine):
            raise SystemExit(f"{path}: run {tuple(key)} was written with another run_hash; "
                             "the spec, srmapp or srmcore changed, use a new OUT_DIR")
        if any(d["kind"] == "run" for d in mine):
            continue
        prior = {d["id"]: PriorEvaluation(d["status"], d["feasible"], d["error"]) for d in mine}
        label = f"ratio {key.ratio:g} {key.cooling} seed {key.seed}"

        def on_evaluation(ev, seconds, key=key, rhash=rhash, label=label):
            if stop():
                return
            append_line(path, design_line(ev, key, rhash, seconds))
            print(f"{label}: {ev.id} {ev.status} feasible={ev.feasible} {seconds:.0f} s", flush=True)

        result = run_search(req, settings, workers=workers, cache_dir=cache_dir, cancel=stop,
                            on_evaluation=on_evaluation, done=prior)
        if result.cancelled or stop():
            return False
        append_line(path, summary_line(result, key, rhash, skipped=len(prior)))
        print(f"{label}: done, {len(result.evaluations)} new, {len(prior)} skipped", flush=True)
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
        finished = run_all(spec, out_dir, cache_dir=cache_dir, workers=args.workers, stop=lambda: bool(got))
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        lock.close()
    if not finished:
        raise SystemExit(128 + got[0])


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser(prog="bike_search")
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run every ratio, seed and cooling of a spec file")
    r.add_argument("spec")
    r.add_argument("out_dir")
    r.add_argument("--cache-dir")
    r.add_argument("--workers", type=int)
    args = ap.parse_args(argv)
    _run(args)


if __name__ == "__main__":
    main()
