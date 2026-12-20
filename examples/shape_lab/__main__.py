"""Run one bounded multiobjective lamination sweep, writing each completed section to SRM Web."""
import argparse
import math
from pathlib import Path
import shutil
import time

from scipy.stats import qmc

from srmcore.model.design import RadialSRMParams
from srmcore.model.errors import MeshRejected
from .geometry import Shape, baseline
from .screen import evaluate, mark_front, options
from .study import REPORT, SEEDS, prepare, publish


def trials(count, seed, diameter):
    """Space-filling joint sampling. Cycle through the four window topologies."""
    yield from SEEDS
    samples = qmc.LatinHypercube(8, seed=seed).random(count)
    for i, u in enumerate(samples):
        d = diameter[0] + u[0]*(diameter[1]-diameter[0])
        yield f"Trial {i+1}", Shape(d, d*(.46+.09*u[1]), 18+6*u[2], 15.2+5*u[3],
                                  1.5+1.4*u[4], 1+u[5],
                                  1+2*u[6] if i%2 else 0, 1+u[7] if i%4>=2 else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, default=REPORT)
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--generations", type=int, default=0)
    ap.add_argument("--children", type=int, default=4)
    ap.add_argument("--extra", type=int, default=0, help="additional Latin hypercube trials")
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--diameter", type=float, nargs=2, default=[165.,235.], metavar=("MIN_MM","MAX_MM"))
    ap.add_argument("--stacks", type=float, nargs="+", default=[55.,70.,90.,115.,145.,190.])
    ap.add_argument("--rms-cap", type=float, default=20.)
    ap.add_argument("--solve", action="store_true", help="also evaluate fields, stress and loss")
    args = ap.parse_args()
    if args.generations and not args.solve:
        ap.error("evolution requires --solve")
    if (args.generations < 0 or args.children < 1 or args.samples < 12 or args.samples%4 or args.extra < 0 or args.workers < 1 or
            not 0 < args.diameter[0] < args.diameter[1] or
            any(not math.isfinite(x) or x<=0 for x in [*args.stacks,*args.diameter,args.rms_cap])):
        ap.error("invalid sampling or physical dimensions")
    path = args.output.resolve()
    if path.exists() or any(path.parent.glob("section-*.json")) or any(path.parent.glob("section-*.dxf")):
        ap.error("choose --output in a new directory to preserve previous shapes and results")
    report = prepare(path, args.samples, trials(args.extra, args.seed, args.diameter))
    if not args.solve:
        return
    stacks = sorted(set([*args.stacks, baseline().stack_length*1000]))
    solve_pending(report, path, stacks, args.rms_cap, args.samples, args.workers)
    if args.generations:
        from .evolution import evolve
        evolve(report,path,args.generations,args.children,args.seed,args.diameter,args.workers,solve_pending)


def solve_pending(report, path, stacks, rms_cap, samples, workers):
    report.update(state="running", rms_cap=rms_cap, stacks=stacks)
    try:
        for item in report["sections"]:
            if item["status"] != "pending":
                continue
            if shutil.disk_usage(path.parent).free < 60e9:
                raise OSError("less than 60 GB free")
            m = RadialSRMParams.model_validate_json((path.parent/(item["key"]+".json")).read_bytes())
            def progress(k, n):
                item["status"] = f"Solving {k}/{n}"
                publish(report,path)
            start = time.perf_counter()
            print(item["name"], flush=True)
            item["status"] = "Meshing"
            publish(report,path)
            try:
                em = evaluate(m,samples,workers,progress)
                rows = options(m,em,stacks,rms_cap)
                item.update(em, status="solved", options=rows)
                mark_front([p for s in report["sections"] for p in s["options"]])
                print(em["torque_nm"],em["stress_factor"],em["iron_w"], flush=True)
            except Exception as error:
                # Gmsh raises plain Exception on a failed CAD primitive.
                if not isinstance(error, (ValueError, MeshRejected)) and type(error) is not Exception:
                    raise
                item.update(status="rejected", notes=[str(error)[:300]], options=[])
                print(item["notes"],flush=True)
            item["elapsed_s"] = time.perf_counter()-start
            publish(report,path)
        report["state"] = "finished"
    finally:
        if report["state"] != "finished":
            report["state"] = "paused"
        publish(report,path)


if __name__ == "__main__":
    main()
