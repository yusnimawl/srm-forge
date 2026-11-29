"""Where does a rating spend its time? Times the main calls of a rating of the 8/6 screening case.

python examples/rating_profile.py [--n-speeds 2] [--cache-dir DIR] [--json PATH]
Run it with PYTHONPATH=src;tests.
"""
import argparse
import collections
import json
import tempfile
import time
from pathlib import Path

import srmapp.losses as lo
import srmapp.thermal as th
import srmcore.thermal.solve as sv
from srmapp.case import CaseInputs, evaluate_design
from srmapp.references import make_8_6
from srmapp.requirements import Requirements
from srmcore.model.design import Design, MeshSettings, RegionMaterials

T = collections.defaultdict(float)
N = collections.Counter()


def wrap(obj, name, label):
    f = getattr(obj, name)

    def g(*a, **k):
        t = time.monotonic()
        try:
            return f(*a, **k)
        finally:
            T[label] += time.monotonic() - t
            N[label] += 1

    setattr(obj, name, g)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-speeds", type=int, default=2)
    ap.add_argument("--cache-dir", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    wrap(th, "min_copper_stroke", "drive_search")
    wrap(th, "stroke_losses", "stroke_losses_total")
    wrap(lo, "stroke_fields", "field_solves")
    wrap(th, "point_heat", "point_heat")
    wrap(sv.ThermalSolver, "steady", "thermal_steady")
    wrap(sv.ThermalSolver, "transient", "thermal_transient")
    wrap(th, "build_network", "build_network")
    wrap(th, "coefficients", "coefficients")
    req = Requirements(peak_power_w=628.0, peak_torque_nm=3.0, base_speed_rpm=2000.0, max_speed_rpm=6000.0,
                       wires=[dict(kind="round", diameter=1.0e-3, outer_diameter=1.08e-3)], phase_current_a=20.0,
                       continuous_power_w=100.0)
    machine = make_8_6(materials=RegionMaterials(stator="10JNEX900", rotor="10JNEX900"), lamination_thickness=1.0e-4)
    inputs = CaseInputs(requirements=req, design=Design(machine=machine, mesh=MeshSettings(preset="screening")))
    cache = Path(args.cache_dir) if args.cache_dir else Path(tempfile.mkdtemp(prefix="prof_"))
    marks = {}
    t0 = time.monotonic()
    evaluate_design(inputs, cache_dir=cache, thermal=True, n_speeds=args.n_speeds,
                    thermal_progress=lambda *_: marks.setdefault("rating", time.monotonic()))
    end = time.monotonic()
    out = dict(rating_s=end - marks["rating"], total_s=end - t0, seconds={k: round(v, 1) for k, v in T.items()},
               calls=dict(N))
    print(json.dumps(out, indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
