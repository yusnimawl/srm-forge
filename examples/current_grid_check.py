"""Current-limit grid record on the Kiyota 18/12 points: `min_copper_stroke` at the measured torque with the coarse
grid (8 limits), the refined grid (8 limits, N_REFINE fine levels) and a 192-level reference. Maps come from the cache.

  PYTHONPATH=src:tests:examples python examples/current_grid_check.py --cache-dir DIR --json PATH
"""
import argparse
import json
import math
import time
from pathlib import Path

import kiyota_18_12 as k18
import kiyota_losses_check as kl
from srmapp.drive.envelope import N_REFINE, min_copper_stroke
from srmcore.maps import build_map
from srmcore.maps.end_winding import end_winding_inductance, with_end_winding

GRIDS = {"coarse": dict(n_limits=8, n_refine=1), "refined": dict(n_limits=8, n_refine=N_REFINE),
         "reference": dict(n_limits=192, n_refine=1)}
YOKES = {"16.3": k18.STATOR_YOKE, "15.5": 0.0155}


def record(s, seconds):
    if s is None:
        return None
    return dict(i_rms=s.i_rms, torque_avg=s.torque_avg, current_limit=float(s.current_limit), psi_on=float(s.psi_on),
                seconds=seconds)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", required=True)
    ap.add_argument("--json", required=True)
    a = ap.parse_args()
    out = {}
    for label, yoke in YOKES.items():
        d = k18.design(preset="full", stator_yoke=yoke)
        with k18.waivers():
            raw = build_map(d, kl.I_MAX, solver="ngsolve", cache_dir=a.cache_dir)
        result = with_end_winding(raw, end_winding_inductance(d.machine, image_factor=kl.IMAGE_FACTOR))
        out[label] = {}
        for name, (rpm, torque, *_rest) in kl.POINTS.items():
            row = {}
            for g, kw in GRIDS.items():
                t0 = time.perf_counter()
                s = min_copper_stroke(result, d.machine, k18.BUS_V, kl.R_PHASE, rpm, torque, **kw)
                row[g] = record(s, time.perf_counter() - t0)
            out[label][name] = row
            print(label, name, {g: (None if r is None else round(r["i_rms"], 2)) for g, r in row.items()}, flush=True)
    Path(a.json).parent.mkdir(parents=True, exist_ok=True)
    Path(a.json).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
