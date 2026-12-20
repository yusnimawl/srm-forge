"""Geometry catalogue and atomic snapshots for the read-only SRM Web view."""
from dataclasses import asdict
import json
from pathlib import Path
import time

from srmapp.sizing.estimates import active_mass
from srmcore.topology.dxf_io import write_dxf
from srmweb.geometry import outline_svg
from .geometry import Shape, baseline, section

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "runs/shape-lab/current.json"
SEEDS = [
    ("Reference", Shape()),
    ("Curved poles", Shape(stator_inset=1.8, rotor_inset=1.5)),
    ("Twin windows", Shape(stator_inset=1.8, rotor_inset=1.5, stator_window=2, rotor_window=1.5)),
    ("Wide rotor", Shape(210, 108, 22, 18, 2.3, 1.4, 2.6, 2)),
    ("Compact", Shape(168, 90, 21, 17, 1.8, 1.2, 0, 1.4)),
    ("Wide stator", Shape(222, 104, 24, 16, 2.8, 1.21, 3, 0)),
    ("Open slot", Shape(182, 98, 19.5, 18, 1.75, 1.3, 0, 0)),
]


def publish(report, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    report["updated"] = time.time()
    temp.write_text(json.dumps(report, allow_nan=False))
    temp.replace(path)


def prepare(path, samples, seeds=SEEDS):
    out = path.parent
    out.mkdir(parents=True, exist_ok=True)
    report = {"state": "preparing", "samples": samples, "sections": [], "rpm": 10342.8, "rejected": []}
    base = baseline()
    for index, (name, shape) in enumerate(seeds):
        try:
            m = section(base, shape)
        except ValueError as exc:
            report["rejected"].append(f"{name} — {exc}")
            continue
        report["sections"].append(store_section(path,index,name,shape,m))
        publish(report, path)
    report["state"] = "ready"
    publish(report, path)
    return report


def store_section(path, index, name, shape, m):
    out = path.parent
    key = f"section-{index:02}"
    (out / (key+".json")).write_text(m.model_dump_json(indent=2))
    (out / (key+".dxf")).write_bytes(write_dxf(m))
    return dict(key=key, name=name, shape=asdict(shape), od=m.stator_outer_diameter*1000,
                rotor=m.rotor_outer_diameter*1000, geometry=outline_svg(m),
                mass=active_mass(m).total, status="pending", options=[])
