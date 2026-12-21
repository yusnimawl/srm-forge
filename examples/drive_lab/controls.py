"""Voltage-limited angle search. EM power remains distinct from shaft output."""

import math
from dataclasses import dataclass

import numpy as np

from srmapp.case import CaseInputs, _fixed
from srmapp.drive.envelope import envelope
from srmapp.drive.ripple import torque_ripple
from srmapp.sizing.estimates import active_mass
from srmapp.turns import (
    END_IMAGE_FACTOR,
    rescale_turns,
    restack,
    ripple_half,
    ripple_limited,
    turns_scale,
)
from srmcore.maps import MapResult, end_winding_inductance, with_end_winding
from srmcore.maps.identity import design_hash
from srmcore.maps.run import require_complete
from srmcore.model.design import Design

from .maps import field_map, fixed


def verify_map(raw, ref, winding):
    """Refuse to score an unrelated map or extrapolate the device limit."""
    require_complete(raw)
    top = winding.current * turns_scale(ref.machine, winding)
    if (
        raw.design_hash != design_hash(ref)
        or raw.preset != ref.mesh.preset
        or raw.circuits != tuple("ABCD")
        or raw.excited != "A"
        or not math.isclose(float(raw.currents[-1]), top)
    ):
        raise ValueError("reference map does not match the winding and design")


@dataclass(frozen=True)
class Model:
    inputs: CaseInputs
    ref: Design
    raw: MapResult

    @classmethod
    def solve(cls, shape, length, cache, workers, iron=None):
        inputs, ref, winding = fixed(shape, length, iron)
        raw = field_map(ref, winding, cache, workers)
        verify_map(raw, ref, winding)
        return cls(inputs, ref, raw)

    def design(self, mm):
        if not math.isfinite(mm) or mm <= 0:
            raise ValueError("expected positive stack")
        req = self.inputs.requirements
        m = self.ref.machine.model_copy(update={"stack_length": mm / 1000})
        actual = self.inputs.design.machine.model_copy(update={"stack_length": mm / 1000})
        design = self.inputs.design.model_copy(update={"machine": actual})
        w = _fixed(self.inputs.model_copy(update={"design": design}))
        raw = restack(self.raw, self.ref.machine, m)
        result = with_end_winding(raw, end_winding_inductance(m, image_factor=END_IMAGE_FACTOR))
        choices = ripple_limited([w], result, m, req)
        if not choices:
            raise ValueError("no current below device peak")
        return actual, m, choices[0], result

    def evaluate(self, mm, fraction=1.0, *, fine=False):
        if not 0 < fraction <= 1:
            raise ValueError("current fraction outside (0,1]")
        actual, m, w, result = self.design(mm)
        req = self.inputs.requirements
        limit = w.current * fraction
        peak = limit + ripple_half(result, m, w, req, limit)[0]
        if peak > req.phase_current_a + 1e-8:
            raise ValueError("device peak exceeded")
        drive = rescale_turns(result, turns_scale(m, w))
        grid = {"n_theta": 361, "n_on": 80, "n_off": 80} if fine else {"n_theta": 181, "n_on": 28, "n_off": 28}
        env = envelope(
            drive,
            m,
            req.bus_voltage_v,
            w.resistance,
            [req.base_speed_rpm, req.max_speed_rpm],
            current_limit=limit,
            rms_limit=self.inputs.j_limit * w.copper_area * w.paths,
            **grid,
        )
        rows = []
        for i, rpm in enumerate(env.speeds_rpm):
            if not np.isfinite(env.torque[i]) or env.torque[i] <= 0:
                raise ValueError("no periodic stroke")
            wave = env.waveforms
            rows.append(
                {
                    "rpm": float(rpm),
                    "torque_nm": float(env.torque[i]),
                    "em_kw": float(env.power[i] / 1000),
                    "dc_w": float(env.copper_loss[i]),
                    "on_deg": math.degrees(env.theta_on[i]),
                    "off_deg": math.degrees(env.theta_off[i]),
                    "rms_a": float(env.i_rms[i]),
                    "j_rms": float(env.i_rms[i] / (w.paths * w.copper_area * 1e6)),
                    "peak_a": float(np.max(wave.current[i])),
                    "voltage_v": float(np.abs(wave.voltage[i]).max()),
                    "ripple": torque_ripple(wave.torque[i], m.n_phases),
                    "loop_error": float(env.work_loop[i] / env.work_torque[i] - 1),
                }
            )
        return {
            "stack_mm": mm,
            "active_kg": active_mass(actual).total,
            "phase_limit_a": limit,
            "design_hash": self.raw.design_hash,
            "filled": int(self.raw.filled.sum()),
            "peak_with_ripple_a": peak,
            "resistance_ohm": w.resistance,
            "winding": {
                "turns_per_pole": w.turns,
                "paths": w.paths,
                "strands": w.strands,
                "reference_turns": m.turns_per_pole,
                "area_per_path_mm2": w.copper_area * 1e6,
                "material": actual.materials.coil,
                "fill": actual.fill_factor,
                "reference_current_a": float(self.raw.currents[-1]),
                "rms_cap_a_mm2": self.inputs.j_limit / 1e6,
                "device_peak_a": req.phase_current_a,
                "bus_v": req.bus_voltage_v,
            },
            "points": rows,
            "min_em_kw": min(r["em_kw"] for r in rows),
        }
