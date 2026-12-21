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


class ShapeSection(Record):
    key: str
    name: str
    od: float
    rotor: float
    geometry: dict
    mass: float
    status: str
    options: list[ShapePoint]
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
    rejected: list[str] = []
