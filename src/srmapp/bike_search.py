"""Bike search command: the bike spec file (converted to a study) and the command line around the study engine."""
from __future__ import annotations

import argparse
import logging
import signal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from srmapp import study
from srmapp.cooling import CoolingSetup
from srmapp.requirements import Requirements
from srmapp.study import (DERIVED, LOW_DISK, MIN_FREE_BYTES, OUTPUT, SETTING_KEYS, SpeedSweep, StudyLocked, StudySpec,
                          check_cache_dir, export_setups, format_report, lock_folder, read_lines, repair_tail,
                          run_all, winners)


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

    def to_study(self, name: str) -> StudySpec:
        if not self.loss_only:
            raise ValueError("only a loss-only bike spec converts to a study")
        return StudySpec(name=name, requirements=self.requirements,
                         speed=SpeedSweep(wheel_rpm=self.wheel_rpm, base_share=self.base_share, ratios=self.ratios),
                         coolings=self.coolings, seeds=self.seeds, settings=self.settings, margin=None,
                         finalists=self.finalists, preset_name="bike")


def _run(args) -> None:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        cache_dir = check_cache_dir(Path(args.cache_dir) if args.cache_dir else out_dir / "cache")
    except ValueError as e:
        raise SystemExit(str(e)) from None
    spec = BikeSpec.model_validate_json(Path(args.spec).read_text()).to_study(out_dir.name or "bike")
    got: list[int] = []

    def handler(signum, frame):
        got.append(signum)

    try:
        with lock_folder(out_dir):
            repair_tail(out_dir / OUTPUT)
            old = {s: signal.signal(s, handler) for s in (signal.SIGTERM, signal.SIGINT)}
            try:
                finished = run_all(spec, out_dir, cache_dir=cache_dir, workers=args.workers, stop=lambda: bool(got),
                                   keep_strokes=args.keep_strokes)
            finally:
                for s, h in old.items():
                    signal.signal(s, h)
    except StudyLocked:
        raise SystemExit(f"another bike search holds {out_dir / 'lock'}") from None
    except study.RunHashMismatch as e:
        raise SystemExit(str(e)) from None
    if LOW_DISK:
        raise SystemExit(f"stopped: {LOW_DISK[0] // 2**30} GB free on {cache_dir}, below {MIN_FREE_BYTES // 2**30} GB; "
                         "free space and run again to resume") from None
    if not finished:
        raise SystemExit(128 + got[0])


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
        export_setups(BikeSpec.model_validate_json(Path(args.spec).read_text()).to_study("bike"), Path(args.out_dir))
    else:
        (_run if args.command == "run" else _report)(args)


if __name__ == "__main__":
    main()
