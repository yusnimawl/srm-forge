"""Reconstruct fixed windings and scale only the axial depth of the 2-D field."""

import hashlib
import json
import math
import os
import time
from dataclasses import asdict
from pathlib import Path

from examples.coupling_check import read_setup
from examples.drive_lab.block_a import (
    ROOT,
    Model,
    design_hash,
    inputs,
    make_solver,
    provenance,
    provenance_hash,
    read_map,
    reference_design,
)
from examples.drive_lab.gate_check import evaluate
from examples.drive_lab.run_block_a import guard, restore_plan
from examples.shape_lab.screen import mechanics
from srmapp.case import FixedWinding
from srmapp.limits import hard_limits
from srmapp.sizing.estimates import active_length, active_mass, mean_turn_length
from srmapp.turns import ripple_half, ripple_limited
from srmcore.mesh import build_machine_mesh
from srmcore.post.rotor_stress import SAFETY_FACTOR

BASE = Path(os.environ.get("BASE", ROOT)).resolve()
OUT = Path(os.environ.get("OUT", ROOT / "runs" / "map1")).resolve()
ARCH = BASE / "runs/drive-lab/block-a-aa93e75"
LEGACY = {
    "H": ("full-accuracy-2/seed3-33c2faff1cb9-s0-full", "09550ade454c42bd"),
    "E": ("full-accuracy/seed1-e460d8d749db-s0-full-jlimit", "6b895d974d3ad0af"),
}
BUSES = (295, 300, 355)
SPEEDS = sorted(
    {
        350,
        500,
        700,
        884,
        1237.6,
        1500,
        1856.4,
        3000,
        5304,
        6630,
        9282,
        10342.8,
        11140.8,
        14851.2,
        15912,
        18564,
        19890,
        19999,
        *range(1000, 20000, 1000),
    }
)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, allow_nan=False, indent=1) + "\n")
    tmp.replace(path)


def read(path):
    return json.loads(path.read_bytes())


def monitor():
    sensor = next(
        p.parent / "temp"
        for p in Path("/sys/class/thermal").glob("thermal_zone*/type")
        if p.read_text().strip() == "x86_pkg_temp"
    )
    stop = guard(OUT, time.time(), BASE / "srmweb.db", temperature=lambda: int(sensor.read_text()) / 1000)

    def interrupted():
        free = int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
        return free < 5_000_000 or stop()

    return interrupted


def load_models():
    plan = OUT / "plan"
    if not plan.exists():
        restore_plan(plan)
    archived = inputs(plan, BASE / "runs/refine-drive/cache")
    models = {"O": archived["section-06", 300], "F": archived["cut", 300]}
    for k, (f, key) in LEGACY.items():
        c = read_setup(BASE / "runs/coupling" / (f + ".srm-setup.json"))
        w = read(ROOT / "docs/validation/coupling" / (f + ".json"))["winding"]
        m = c.design.machine.model_copy(update={"turns_per_pole": w["turns"]})
        fixed = FixedWinding(**{q: w[q] for q in ["turns", "paths", "strands"]})
        c = c.model_copy(update={"design": c.design.model_copy(update={"machine": m}), "winding": fixed})
        ref = reference_design(c)
        raw, saved = read_map(BASE / "cache-bike-studies" / ("map_" + key + ".h5"))
        live = provenance(ref, raw.angles, raw.currents, "A", make_solver("ngsolve"))
        if (
            saved != live
            or provenance_hash(live) != key
            or raw.filled.any()
            or design_hash(ref) != raw.design_hash
        ):
            raise ValueError("unverified archived map " + key)
        models[k] = Model(c, ref, raw)
        built = models[k].design(m.stack_length * 1000)[2]
        if not math.isclose(built.resistance, w["resistance_ohm"]) or built.current != w["current_a"]:
            raise ValueError("archived winding mismatch")
    return models


def replay(models):
    rows = {}
    for i, (key, kw) in enumerate([("O", 18.117), ("F", 17.916)], 1):
        row, _ = evaluate(models[key], ARCH / f"attempt-{i:02}")
        if not row["valid"] or abs(row["shaft_w"][0] - 1000 * kw) > 0.5:
            raise ValueError("archived replay differs")
        rows[key] = row
    save(OUT / "archive.json", rows)


def stack(model, kg):
    m = model.inputs.design.machine

    def mass(scale):
        return active_mass(m.model_copy(update={"stack_length": scale * m.stack_length})).total

    return m.stack_length * 1000 * (1 if kg is None else 1 + (kg - mass(1)) / (mass(2) - mass(1)))


def describe(model, key, kg, elastic):
    mm = stack(model, kg)
    a, m, w, result = model.design(mm)
    req = model.inputs.requirements
    mass = active_mass(a)
    if not math.isclose(mass.copper, w.copper_mass) or not math.isclose(
        w.copper_area, model.design(model.ref.machine.stack_length * 1000)[2].copper_area
    ):
        raise ValueError("conductor mismatch")
    assert (
        req.phase_current_a == 170
        and req.max_bus_voltage_v == 420
        and req.switching_frequency_hz == 20000
        and req.winding_temperature_c == 120
        and model.inputs.j_limit == 2e7
    )
    limits = hard_limits(req.model_copy(update={"max_speed_rpm": 19999}), a)
    maxrpm = 19999
    if elastic:
        maxrpm = min(
            maxrpm,
            math.floor(
                19999
                * math.sqrt(
                    min(
                        elastic["stress_factor"] / SAFETY_FACTOR,
                        0.5 * a.air_gap * 1e6 / elastic["tip_displacement_um"],
                    )
                )
            ),
        )
    for x in limits:
        if x.status != "pass" and not (x.name == "rotor_stress" and elastic):
            raise ValueError(x.note)
    if active_length(a) > req.max_length_m:
        raise ValueError("length")
    from srmapp.case import _fixed

    c = model.inputs.model_copy(update={"design": model.inputs.design.model_copy(update={"machine": a})})
    caps = {
        bus: ripple_limited(
            [_fixed(c)],
            result,
            m,
            req.model_copy(update={"bus_voltage_v": bus, "max_bus_voltage_v": bus, "boost": None}),
        )[0].current
        for bus in BUSES
    }
    return {
        "id": key + ("-original" if kg is None else f"-{kg:.1f}"),
        "section": key,
        "mm": mm,
        "kg": mass.total,
        "parts": asdict(mass),
        "motor_hash": design_hash(c.design),
        "case_hash": digest(c.model_dump(mode="json")),
        "reference": design_hash(model.ref),
        "maxrpm": maxrpm,
        "elastic": elastic,
        "limits": [asdict(t) for t in limits],
        "length_mm": active_length(a) * 1e3,
        "phases": a.n_phases,
        "rotor": a.n_rotor_poles,
        "turns": w.turns,
        "paths": w.paths,
        "strands": w.strands,
        "area_mm2": w.copper_area * 1e6,
        "fill": a.fill_factor,
        "turn_length_mm": mean_turn_length(a) * 1e3,
        "end_per_turn_mm": mean_turn_length(a) * 1e3 - 2 * mm,
        "resistance": w.resistance,
        "cap": w.current,
        "device": w.current + ripple_half(result, m, w, req, w.current)[0],
        "loaded_ripple_caps": caps,
        "material": a.materials.coil,
        "polarity": str(a.coil_polarity),
    }


def prepare():
    cancel = monitor()
    models = load_models()
    replay(models)
    rows = []
    for k, model in models.items():
        el = None
        if k in ("O", "F"):
            if cancel():
                raise RuntimeError("paused")
            path = OUT / (k + "-elastic.json")
            if not path.exists():
                mesh = build_machine_mesh(model.ref)
                el = mechanics(mesh, model.ref.machine.model_copy(update={"max_speed_rpm": 19999}))
                save(path, el)
            el = read(path)
        for goal in (None, 6.9999, 7.5, 8.0, 8.5, 9.0, 9.5):
            try:
                row = describe(model, k, goal, el)
            except ValueError as exc:
                row = {"section": k, "target": goal, "rejected": str(exc)}
            rows.append(row)
            print(k, goal, row.get("kg"), row.get("maxrpm"), row.get("rejected", ""), flush=True)
    save(OUT / "motors.json", rows)


if __name__ == "__main__":
    prepare()
