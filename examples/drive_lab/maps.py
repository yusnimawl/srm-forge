"""One reference-turn screening map per section, shared across control and length trials."""

import json
from pathlib import Path

from examples.polarity_iron_loss import SETUP, freeze
from examples.shape_lab.geometry import Shape, baseline, section
from srmapp.case import _fixed, reference_design
from srmapp.turns import turns_scale
from srmcore.maps import build_map
from srmcore.model.design import Design, MeshSettings
from srmcore.model.validator import validate_params
from srmcore.topology.imported import check_iron

SOURCE = Path(__file__).resolve().parents[2] / "docs/validation/shape-lab/results.json"


def finalists():
    record = json.loads(SOURCE.read_text())
    for row in record["refinement"]:
        seed = next(s for s in record["sections"] if s["key"] == row["key"])
        yield row["key"], Shape(**seed["shape"]), row["matched"]["stack_mm"]


def fixed(shape, stack_mm, iron=None):
    machine = section(baseline(), shape).model_copy(update={"stack_length": stack_mm / 1000})
    if iron is not None:
        machine = machine.model_copy(update={"iron": iron})
        if any(i.severity == "error" for i in check_iron(machine)):
            raise ValueError("invalid imported lamination")
    errors = [i.rule for i in validate_params(machine) if i.severity == "error"]
    if errors:
        raise ValueError(errors)
    design = Design(machine=machine, mesh=MeshSettings(preset="screening"))
    inputs = freeze(SETUP)["alternating"].model_copy(update={"design": design})
    winding = _fixed(inputs)
    if not winding or (winding.turns, winding.paths, winding.strands) != (59, 2, 1):
        raise ValueError("unexpected study winding")
    return inputs, reference_design(inputs), winding


def field_map(ref, winding, cache, workers, angles=20, currents=7):
    # This experiment never changes turns or paths. Cover exactly the phase device limit.
    top = winding.current * turns_scale(ref.machine, winding)
    return build_map(
        ref,
        top,
        n_angles=angles,
        n_currents=currents,
        workers=workers,
        cache_dir=cache,
        progress=lambda k, n: print(k, n, flush=True) if k % 25 == 0 else None,
    )
