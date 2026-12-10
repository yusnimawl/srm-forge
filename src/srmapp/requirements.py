"""Vehicle-motor requirements (v0 spec §3, v0a-2 spec §3.2): peak and, optionally, continuous power, cooling and the hot-spot limit. Wire mode when wires are given, density mode otherwise."""
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .cooling import CoolingSetup
from .mechanical import BearingSetup
from .wire import Wire

# Same plausibility window as the srmcore validator's stator_outer_diameter unit rule.
_OD_RANGE = (0.01, 2.0)
_POWER_TOLERANCE = 0.10


class Boost(BaseModel):
    """A short boost: the largest shaft torque per speed held for `duration_s` at `bus_voltage_v`. `power_w` is the
    reference the result is shown against; it never limits the design."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    power_w: float = Field(gt=0)
    bus_voltage_v: float = Field(gt=0)
    duration_s: float = Field(gt=0)


class Requirements(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # power and torque are at the motor shaft; the caller converts wheel power (28 kW / 0.93 for the bike)
    peak_power_w: float = Field(gt=0)
    peak_torque_nm: float = Field(gt=0)
    base_speed_rpm: float = Field(gt=0)
    max_speed_rpm: float = Field(gt=0)
    bus_voltage_v: float = Field(default=400.0, gt=0)
    max_outer_diameter_m: float | None = Field(default=None, gt=0)
    max_mass_kg: float | None = Field(default=None, gt=0)
    max_length_m: float | None = Field(default=None, gt=0)         # stack plus both end windings (the `active_volume` length)
    wires: tuple[Wire, ...] = ()                                   # wire mode when non-empty
    phase_current_a: float | None = Field(default=None, gt=0)      # inverter peak phase current, A
    switching_frequency_hz: float | None = Field(default=None, gt=0)   # inverter switching frequency; None: no ripple limit
    max_bus_voltage_v: float | None = Field(default=None, gt=0)    # highest bus voltage for the ripple; None: bus_voltage_v
    max_slot_fill: float = Field(default=0.6, gt=0, le=0.9)        # outer wire area / coil-side area
    winding_temperature_c: float = Field(default=120.0, ge=-40, le=250)   # copper temperature for resistance and AC loss
    cut_process: Literal["unspecified", "wedm", "punching", "laser"] = "unspecified"   # lamination cutting process
    continuous_power_w: float | None = Field(default=None, gt=0)   # at the shaft
    peak_duration_s: float = Field(default=30.0, gt=0)
    insulation_class: Literal["B", "F", "H"] = "H"
    cooling: CoolingSetup = CoolingSetup()
    bearing: BearingSetup = BearingSetup()                          # friction and windage; placeholder until chosen
    boost: Boost | None = None                                      # a rated output only; None: no boost pass. The boost bus voltage also enters the ripple limit of the device peak, so it can lower winding currents when it is the highest voltage

    @field_validator("max_outer_diameter_m", "max_length_m")
    @classmethod
    def _metres(cls, value):
        if value is not None and not _OD_RANGE[0] <= value <= _OD_RANGE[1]:
            raise ValueError(f"{value} is outside {_OD_RANGE} metres; lengths are in metres")
        return value

    @model_validator(mode="after")
    def _consistent(self):
        if self.wires and self.phase_current_a is None:
            raise ValueError("wire mode (wires given) needs phase_current_a")
        if self.max_bus_voltage_v is not None and self.max_bus_voltage_v < self.bus_voltage_v:
            raise ValueError("max_bus_voltage_v must not be below bus_voltage_v")
        if (self.boost is not None and self.max_bus_voltage_v is not None
                and self.boost.bus_voltage_v > self.max_bus_voltage_v):
            raise ValueError("boost.bus_voltage_v must not exceed max_bus_voltage_v")
        if self.max_speed_rpm < self.base_speed_rpm:
            raise ValueError("max_speed_rpm must not be below base_speed_rpm")
        power_at_base = self.peak_torque_nm * self.base_speed_rpm * 2 * math.pi / 60
        if abs(power_at_base - self.peak_power_w) > _POWER_TOLERANCE * self.peak_power_w:
            raise ValueError(f"power {self.peak_power_w:.0f} W disagrees with torque x base speed "
                             f"= {power_at_base:.0f} W by more than {_POWER_TOLERANCE:.0%}")
        return self

    @property
    def hot_spot_limit_c(self) -> float:
        """Winding class temperature minus 20 K (spec decision 5): B 110, F 135, H 160 degC."""
        return {"B": 130.0, "F": 155.0, "H": 180.0}[self.insulation_class] - 20.0

    @property
    def wire_mode(self) -> bool:
        return bool(self.wires)
