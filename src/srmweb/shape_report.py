"""The subset of the offline screening report exposed to authenticated viewers."""
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Record(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class ShapePoint(Record):
    stack_mm: float
    torque_nm: float
    mass_kg: float
    iron_w: float
    dc_w: float
    j_rms: float
    heat_flux: float
    stress_factor: float
    ripple: float
    saliency: float
    flux_wb: float
    front: bool
    excluded: list[str]


class ShapeDrivePoint(Record):
    """One retuned point at a fixed length. Never scaled by the stack controls."""
    rpm: float
    stack_mm: float
    mass_kg: float
    bus_v: float
    em_kw: float
    covered_kw: float
    nominal_shaft_kw: float
    peak_a: float
    j_rms: float
    iron_w: float
    ripple: float
    torque_nm: list[float]
    on_deg: float
    off_deg: float


class ShapeDriveSeries(Record):
    """A comparison with no corresponding imposed-current stack sweep."""
    key: str
    name: str
    drive: list[ShapeDrivePoint]


class ShapeSection(Record):
    key: str
    name: str
    od: float
    rotor: float
    geometry: dict
    mass: float
    status: str
    options: list[ShapePoint]
    drive: list[ShapeDrivePoint] | None = None
    waveform: list[float] = []
    notes: list[str] = []
    peak_mpa: float | None = None
    peak_t: float | None = None


class ShapeReport(Record):
    state: Literal["empty", "preparing", "ready", "running", "finished", "paused"] = "empty"
    samples: int = 0
    rpm: float = 10342.8
    updated: float = 0
    sections: list[ShapeSection] = []
    drive_only: list[ShapeDriveSeries] | None = None
    rejected: list[str] = []
