"""Find which unfavourable cooling row makes the rated hot-spot check fail, per design and winding.

Usage: python examples/rated_row_diagnosis.py SETUP [SETUP ...] --out-dir DIR --cache-dir DIR [--max-windings N]
                                               [--rows nominal single all stack] [--workers N] [--n-speeds N]
Run line: PYTHONPATH=src python -u examples/rated_row_diagnosis.py runs/bike-smoke-stack/setups/*.srm-setup.json
          --out-dir runs/rated-row-diagnosis --cache-dir cache-bike

For each setup file the map and the winding choice are built as `evaluate_design` builds them. Every EM-feasible ranked
winding (the rated set's torque-first order, at most `--max-windings`) gets a thermal context, and `check_requirement`
runs once per row set: `nominal` (no row), `single` (each row of `srmapp.cooling.ROWS` alone) and `all` (the rated set).
Each result is appended to `OUT_DIR/checks.jsonl` as one line (resumable: lines already there are skipped); an error is
logged as an `error` line and the run goes on. `OUT_DIR/summary.md` is rewritten at the end. Nothing is rated and no
source file changes."""
import argparse
import json
import time
import traceback
from pathlib import Path

from srmapp.cooling import ROWS
from srmapp.evaluate import _torque_first
from srmapp.case import map_request
from srmapp.evaluate import StageTwoGrid
from srmapp.turns import choose_turns
from srmapp.thermal import check_requirement, thermal_context
from srmcore.maps import build_map
from srmcore.maps.end_winding import end_winding_inductance, with_end_winding
from srmapp.turns import END_IMAGE_FACTOR
from srmweb.setup import SetupFile, case_inputs_from_setup


def row_sets(which: list[str]) -> dict[str, frozenset]:
    out = {}
    if "nominal" in which:
        out["nominal"] = frozenset()
    if "single" in which:
        out.update({r: frozenset([r]) for r in ROWS})
    if "all" in which:
        out["all"] = frozenset(ROWS)
    if "stack" in which:
        out["stack"] = None  # check_requirement's default: the statistical stack
    return out


def done_keys(path: Path) -> set[tuple]:
    if not path.exists():
        return set()
    keys = set()
    for line in path.read_text().splitlines():
        d = json.loads(line)
        if d.get("verdict") != "error":
            keys.add((d["design"], d["winding"], d["row_set"]))
    return keys


def append(path: Path, rec: dict) -> None:
    with path.open("a") as f:
        f.write(json.dumps(rec) + "\n")
        f.flush()


def summary(path: Path, out: Path) -> None:
    recs = [json.loads(line) for line in path.read_text().splitlines()]
    lines = ["# Rated row diagnosis", ""]
    for design in sorted({r["design"] for r in recs}):
        rs = [r for r in recs if r["design"] == design and r["verdict"] != "error"]
        windings = sorted({r["winding"] for r in rs})
        verdict = {(r["winding"], r["row_set"]): r["verdict"] for r in rs}
        single = [r for r in ROWS if all(verdict.get((w, r)) == "fail" for w in windings if (w, r) in verdict)
                  and any((w, r) in verdict for w in windings)]
        passing = [w for w in windings if verdict.get((w, "stack")) == "ok"]
        passing_worst = [w for w in windings if verdict.get((w, "all")) == "ok"]
        errors = sum(1 for r in recs if r["design"] == design and r["verdict"] == "error")
        lines += [f"## {design}", "",
                  f"- windings checked: {len(windings)}; error lines: {errors}",
                  f"- rows that fail alone on every checked winding: {', '.join(single) or 'none'}",
                  f"- windings that pass the rated set (statistical stack): {', '.join(passing) or 'none'}",
                  f"- windings that pass the worst case (every row at once): {', '.join(passing_worst) or 'none'}", "",
                  "| winding | " + " | ".join(["nominal", *ROWS, "all", "stack"]) + " |",
                  "|" + "---|" * (len(ROWS) + 4)]
        for w in windings:
            cells = []
            for k in ["nominal", *ROWS, "all", "stack"]:
                r = next((x for x in rs if x["winding"] == w and x["row_set"] == k), None)
                cells.append("" if r is None else r["verdict"] if r["verdict"] == "ok" else
                             f"fail {r['reason'] and r['reason'][:2]} {r['rpm']:.0f}")
            lines.append(f"| {w} | " + " | ".join(cells) + " |")
        lines.append("")
    out.write_text("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("setups", type=Path, nargs="+")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--cache-dir", type=Path, required=True)
    ap.add_argument("--max-windings", type=int, default=12)
    ap.add_argument("--rows", nargs="+", choices=["nominal", "single", "all", "stack"], default=["nominal", "single", "all", "stack"])
    ap.add_argument("--workers", type=int)
    ap.add_argument("--n-speeds", type=int, default=6)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    log = args.out_dir / "checks.jsonl"
    done = done_keys(log)
    sets = row_sets(args.rows)
    for setup in args.setups:
        name = setup.name.split(".")[0]
        try:
            inputs = case_inputs_from_setup(SetupFile.model_validate_json(setup.read_text()))
            req, s = inputs.requirements, inputs.search_settings()
            design, i_map, stage = map_request(inputs)
            raw = build_map(design, i_map, solver="ngsolve", workers=args.workers, n_angles=StageTwoGrid().n_angles,
                            n_currents=StageTwoGrid().n_currents, cache_dir=args.cache_dir)
            result = with_end_winding(raw, end_winding_inductance(design.machine, image_factor=END_IMAGE_FACTOR))
            choice = choose_turns(result, design.machine, req, j_peak=s.j_peak, j_limit=s.j_limit, j_peak_max=s.peak_cap,
                                  margin=s.resolved_margin, only=None, workers=args.workers)
            ranked = _torque_first(choice.ranked)[:args.max_windings]
        except Exception:
            append(log, dict(design=name, winding=None, row_set=None, verdict="error", error=traceback.format_exc()))
            continue
        print(f"{name}: {len(choice.ranked)} EM-feasible windings, checking {len(ranked)}", flush=True)
        for cand in ranked:
            w = cand.winding
            wid = f"{w.turns}x{w.paths}@{w.current:.1f}A"
            todo = {k: v for k, v in sets.items() if (name, wid, k) not in done}
            if not todo:
                continue
            try:
                ctx = thermal_context(req, design, result, w, workers=args.workers, cache_dir=args.cache_dir)
            except Exception:
                append(log, dict(design=name, winding=wid, row_set=None, verdict="error", error=traceback.format_exc()))
                continue
            for key, rows in todo.items():
                t0 = time.monotonic()
                try:
                    c = check_requirement(ctx, args.n_speeds, rows)
                    hot = [x for x in (*c.continuous_hot_c, *c.peak_hot_c) if x == x]
                    head = c.headroom_k
                    if head != head:  # fallback when the check carries none
                        head = ctx.limit - (c.hot_c if not c.holds and c.hot_c == c.hot_c else max(hot, default=float("nan")))
                    rec = dict(design=name, winding=wid, row_set=key, verdict="ok" if c.holds else "fail", reason=c.reason,
                               which=c.which, rpm=c.rpm, headroom_k=head, em_ratio=cand.worst,
                               seconds=time.monotonic() - t0)
                except Exception:
                    rec = dict(design=name, winding=wid, row_set=key, verdict="error", error=traceback.format_exc())
                append(log, rec)
                print(json.dumps({k: v for k, v in rec.items() if k != "error"}), flush=True)
    summary(log, args.out_dir / "summary.md")


if __name__ == "__main__":
    main()
