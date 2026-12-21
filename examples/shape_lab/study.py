"""Geometry catalogue and atomic snapshots for the read-only SRM Web view."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time

from srmapp.sizing.estimates import active_mass
from srmcore.model.design import RadialSRMParams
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
    report["updated"] = time.time()
    payload = json.dumps(report, allow_nan=False)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(payload)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def prepare(path, samples, seeds=SEEDS):
    if path.name.startswith("section-"):
        raise ValueError("section- is reserved for model and drawing files")
    out = path.parent
    out.mkdir(parents=True, exist_ok=True)
    report = {"state": "preparing", "samples": samples, "sections": [], "rpm": 10342.8, "rejected": []}
    base = baseline()
    for name, shape in seeds:
        try:
            m = section(base, shape)
        except ValueError as exc:
            report["rejected"].append(f"{name} — {exc}")
            continue
        sections = report["sections"]
        sections.append(store_section(path, len(sections), name, shape, m))
        publish(report, path)
    report["state"] = "ready"
    publish(report, path)
    return report


def store_section(path, index, name, shape, m):
    out = path.parent
    key = f"section-{index:02}"
    model = m.model_dump_json(indent=2).encode()
    drawing = write_dxf(m)
    model_path = out / f"{key}.json"
    with model_path.open("xb") as stream:
        try:
            with (out / f"{key}.dxf").open("xb") as dxf:
                stream.write(model)
                dxf.write(drawing)
        except Exception:
            model_path.unlink()
            raise
    return dict(key=key, name=name, shape=asdict(shape), model_sha256=hashlib.sha256(model).hexdigest(),
                od=m.stator_outer_diameter*1000,
                rotor=m.rotor_outer_diameter*1000, geometry=outline_svg(m),
                mass=active_mass(m).total, status="pending", options=[])


def load_section(path, item):
    """Keep solver inputs tied to the section that produced the displayed outline."""
    key = item["key"]
    if not re.fullmatch(r"section-[0-9]{2,}", key):
        raise ValueError("invalid section key")
    raw = (path.parent / f"{key}.json").read_bytes()
    expected = item.get("model_sha256")
    if expected is None:
        # Original reports did not record a model hash. Rebuild from the saved parameters.
        original = section(baseline(), Shape(**item["shape"]))
        expected = hashlib.sha256(original.model_dump_json(indent=2).encode()).hexdigest()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"model differs from the recorded geometry for {key}")
    return RadialSRMParams.model_validate_json(raw)
