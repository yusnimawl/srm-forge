"""Watch the memory of one case evaluation while its thermal rating solves strokes.

Usage: python examples/rating_memory_probe.py SETUP --cache-dir DIR [--every N] [--max-strokes N] [--workers N]
                                              [--json PATH]
Run line: python examples/rating_memory_probe.py SETUP.srm-setup.json --cache-dir DIR --every 5 --json OUT.json

Runs `evaluate_design` with thermal on and takes a memory sample (process RSS and peak from /proc/self/status, and the
cgroup v2 counters of the process's own cgroup when they exist) at every `--every` new strokes. With `--max-strokes`
the evaluation is cancelled after that many strokes. Each sample prints as one JSON line, then the summary."""
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np

import srmapp
import srmapp.thermal as th
from srmapp.case import evaluate_design
from srmweb.setup import SetupFile, case_inputs_from_setup

MB = 1024 * 1024
CG_ROOT = Path("/sys/fs/cgroup")


def memory_stat(text: str) -> dict[str, int]:
    """The `key value` lines of a cgroup memory.stat file."""
    out = {}
    for line in text.splitlines():
        k, _, v = line.partition(" ")
        if v.strip().isdigit():
            out[k] = int(v)
    return out


def cgroup_dir(proc_cgroup: str, root: Path = CG_ROOT) -> Path | None:
    """The cgroup v2 directory named by the `0::/path` line of /proc/self/cgroup; None without one."""
    for line in proc_cgroup.splitlines():
        if line.startswith("0::"):
            return root / line[3:].strip().lstrip("/")
    return None


def _read(path: Path) -> str | None:
    try:
        return path.read_text()
    except OSError:
        return None


def _mb(text: str | None) -> float | None:
    return None if text is None or not text.strip().isdigit() else int(text) / MB


def sample(n_strokes: int, t0: float, cgroup: Path | None) -> dict:
    status = {}
    for line in (_read(Path("/proc/self/status")) or "").splitlines():
        k, _, v = line.partition(":")
        if k in ("VmRSS", "VmHWM"):
            status[k] = int(v.split()[0]) / 1024      # kB to MB
    stat = memory_stat(_read(cgroup / "memory.stat") or "") if cgroup else {}
    cg = (lambda name: _mb(_read(cgroup / name)) if cgroup else None)
    return dict(stroke=n_strokes, t_s=time.monotonic() - t0, rss_mb=status.get("VmRSS"), hwm_mb=status.get("VmHWM"),
                cg_current_mb=cg("memory.current"), cg_swap_mb=cg("memory.swap.current"), cg_peak_mb=cg("memory.peak"),
                anon_mb=stat["anon"] / MB if "anon" in stat else None,
                file_mb=stat["file"] / MB if "file" in stat else None)


def slope_mb(samples: list[dict], key: str = "rss_mb") -> float:
    """Least-squares slope of `key` against the stroke count; NaN with fewer than two samples."""
    if len(samples) < 2:
        return math.nan
    return float(np.polyfit([s["stroke"] for s in samples], [s[key] for s in samples], 1)[0])


def _num(x) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else x


def _check(c):
    return None if c is None else dict(holds=c.holds, reason=c.reason, rpm=_num(c.rpm), headroom_k=_num(c.headroom_k))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("setup", type=Path)
    ap.add_argument("--cache-dir", type=Path, required=True)
    ap.add_argument("--every", type=int, default=5)
    ap.add_argument("--max-strokes", type=int)
    ap.add_argument("--workers", type=int)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    inputs = case_inputs_from_setup(SetupFile.model_validate_json(args.setup.read_text()))
    cgroup = cgroup_dir(_read(Path("/proc/self/cgroup")) or "")
    t0 = time.monotonic()
    samples: list[dict] = []
    count = 0
    stroke = th.ThermalContext.stroke

    def counted(self, rpm, torque):
        nonlocal count
        fresh = (rpm, torque) not in self.strokes
        s = stroke(self, rpm, torque)
        if fresh:
            count += 1
            if count % args.every == 0:
                samples.append(sample(count, t0, cgroup))
                print(json.dumps(samples[-1]), flush=True)
        return s

    th.ThermalContext.stroke = counted
    max_strokes = args.max_strokes
    ev = evaluate_design(inputs, case_id=args.setup.name.split(".")[0], thermal=True, n_speeds=6,
                         workers=args.workers, cache_dir=args.cache_dir,
                         cancel=lambda: max_strokes is not None and count >= max_strokes)
    samples.append(sample(count, t0, cgroup))
    w = ev.winding
    out = dict(setup=str(args.setup), srmapp=srmapp.__version__, every=args.every, max_strokes=max_strokes,
               n_strokes=count, samples=samples, hwm_mb=max(s["hwm_mb"] for s in samples), slope_mb=_num(slope_mb(samples)),
               seconds=time.monotonic() - t0, status=ev.status, feasible=ev.feasible,
               rated_continuous_kw_per_kg=_num(ev.rated_continuous_kw_per_kg),
               rated_peak_kw_per_kg=_num(ev.rated_peak_kw_per_kg),
               nominal_continuous_kw_per_kg=_num(ev.nominal_continuous_kw_per_kg),
               nominal_peak_kw_per_kg=_num(ev.nominal_peak_kw_per_kg),
               worst_continuous_kw_per_kg=_num(ev.worst_continuous_kw_per_kg),
               worst_peak_kw_per_kg=_num(ev.worst_peak_kw_per_kg),
               thermal_check=_check(ev.thermal_check), worst_check=_check(ev.worst_check),
               winding=None if w is None else dict(turns=w.turns, paths=w.paths, current_a=w.current))
    print(json.dumps(out, indent=2))
    if args.json:
        args.json.write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
