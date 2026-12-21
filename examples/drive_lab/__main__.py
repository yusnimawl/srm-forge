"""Offline four-stage comparison. Explicit --solve starts the field and thermal work."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from srmcore.topology.imported import to_segments

from .controls import Model
from .joint import joint
from .maps import finalists
from .physics import fields, transient
from .search import benchmark, grid_check
from .topology import cut


def rms_fields(waves):
    return {
        key: {"xy": frame.centroids, "b": np.sqrt(np.mean(np.sum(frame.b**2, axis=-1), axis=0))}
        for key, frame in (("stator", waves.stator), ("rotor", waves.rotor))
    }


def analyze(model, cache, workers, refine=False):
    mm = model.ref.machine.stack_length * 1000
    screen = model.evaluate(mm, fine=True)
    rows = [joint(model, mm, p, cache, workers)[0] for p in screen["points"]]
    result = {"screen": screen, "coupled": rows}
    if refine:
        result["more_angles"] = [joint(model, mm, p, cache, workers, samples=32)[0] for p in screen["points"]]
    rpm = model.inputs.requirements.base_speed_rpm
    data = fields(model, rpm, cache, workers)
    result["pulse"] = transient(model, data, rpm)
    return result, rms_fields(data[-1].fields)


def contours(machine):
    """Record one complete window per part in metres, repeated by pole count."""
    return {
        name: [e.start for e in to_segments(holes[0])]
        for name, holes in (("stator", machine.iron.stator_holes), ("rotor", machine.iron.rotor_holes))
    }


def run(cache, workers):
    models = {}
    report = {"cases": {}}
    seeds = list(finalists())
    if {key for key, _, _ in seeds} != {"section-00", "section-06", "section-10"} or len(seeds) != 3:
        raise ValueError("unexpected shape comparison inputs")
    for key, shape, mm in seeds:
        print(key, flush=True)
        models[key] = Model.solve(shape, mm, cache, workers)
        result, frames = analyze(models[key], cache, workers, refine=key == "section-06")
        report["cases"][key] = result
        if key == "section-06":
            opened = models[key].inputs.design.machine
            changed, dxf = cut(opened, frames)
            cut_model = Model.solve(shape, mm, cache, workers, iron=changed.iron)
            report["cases"]["cut"] = analyze(cut_model, cache, workers, refine=True)[0]
            report["windows_m"] = contours(changed)
    report["trials"] = {str(seed): benchmark(models, seed) for seed in (3, 7, 11)}
    report["grid"] = grid_check(models)
    return report, changed, dxf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new directory for the complete comparison")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--solve", action="store_true", required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    cache = args.cache.resolve()
    if out.exists() or args.workers < 1 or cache.is_relative_to(out):
        parser.error("use a new output directory, a separate cache and positive worker count")
    out.parent.mkdir(parents=True, exist_ok=True)
    report, machine, drawing = run(cache, args.workers)
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        (folder / "cut.dxf").write_bytes(drawing)
        (folder / "cut.json").write_text(machine.model_dump_json(indent=2))
        (folder / "results.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n")
        folder.rename(out)


if __name__ == "__main__":
    main()
