"""Attach fixed-length, retuned strokes to a finished local Shapes snapshot."""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from examples.shape_lab.study import load_section, publish
from srmcore.maps.identity import design_hash
from srmweb.geometry import outline_svg
from srmweb.shape_report import ShapeDrivePoint, ShapeReport

from .refine import RATED_ALLOWANCE, SAMPLES, designs, screening_interval

SECTIONS = {"section-06": "Open slot", "cut": "Field cut"}


def displayed_point(record, screen):
    row = record["selected"]
    if row is None:
        raise ValueError("missing settled stroke")
    grid = screening_interval(row)
    if grid is None or grid != record["allowance_grid"]:
        raise ValueError("invalid drive screen")
    torque = np.asarray(record["full_nm"])
    rpm = row["rpm"]
    if (
        torque.shape != (SAMPLES,)
        or not math.isclose(float(torque.mean()) * rpm * math.pi / 30000, row["em_kw"])
        or not math.isclose(float(np.ptp(torque) / torque.mean()), row["ripple_em"])
    ):
        raise ValueError("inconsistent torque trace")
    losses = record["losses"]
    if not math.isclose(
        row["em_kw"] - (losses["iron_w"] + losses["mechanical_w"]) / 1000, losses["nominal_shaft_kw"]
    ):
        raise ValueError("inconsistent loss budget")
    return ShapeDrivePoint(
        rpm=rpm,
        stack_mm=screen["stack_mm"],
        mass_kg=screen["active_kg"],
        bus_v=screen["winding"]["bus_v"],
        em_kw=row["em_kw"],
        covered_kw=grid["covered_kw"],
        nominal_shaft_kw=losses["nominal_shaft_kw"],
        peak_a=row["peak_with_ripple_a"],
        j_rms=row["j_rms_a_mm2"],
        iron_w=losses["iron_w"],
        ripple=row["ripple_em"],
        torque_nm=record["full_nm"],
        on_deg=row["on_deg"],
        off_deg=row["off_deg"],
    ).model_dump()


def attach(path, refinement):
    original = path.read_bytes()
    report = json.loads(original)
    if report["state"] != "finished" or refinement["allowance"] != RATED_ALLOWANCE:
        raise ValueError("expected finished shape study and original allowance")
    drive_only = []
    for key, name in SECTIONS.items():
        matches = [s for s in report["sections"] if s["name"] == name]
        if len(matches) > 1 or (not matches and key != "cut"):
            raise ValueError(f"expected one {name} section")
        section = matches[0] if matches else None
        # The saved window vertices pin Field cut even when it has no stack sweep.
        inputs, ref, _, _ = designs(key)
        data = refinement["cases"][key]
        screen = data["map"]
        length = inputs.design.machine.stack_length
        req = inputs.requirements
        if section is not None:
            actual = load_section(path, section)
            if (
                section["status"] != "solved"
                or actual.model_copy(update={"stack_length": length}) != inputs.design.machine
                or section["geometry"] != outline_svg(actual)
            ):
                raise ValueError(f"refined geometry mismatch for {name}")
        if design_hash(ref) != screen["design_hash"] or not math.isclose(screen["stack_mm"], 1000 * length):
            raise ValueError(f"refined geometry mismatch for {name}")
        angles = np.asarray(data["angles_rad"])
        if angles.shape != (SAMPLES,) or not np.allclose(
            angles, np.arange(SAMPLES) * math.pi / (3 * SAMPLES), atol=1e-12, rtol=0
        ):
            raise ValueError("expected one evenly sampled 60-degree pitch")
        points = [displayed_point(p, screen) for p in data["points"]]
        if [p["rpm"] for p in points] != [req.base_speed_rpm, req.max_speed_rpm]:
            raise ValueError("incomplete speed comparison")
        if any(
            p["bus_v"] != req.bus_voltage_v
            or not 0 < p["peak_a"] <= req.phase_current_a
            or not 0 < p["j_rms"] <= inputs.j_limit / 1e6
            or p["mass_kg"] <= 0
            for p in points
        ):
            raise ValueError("invalid mass or drive limits")
        if section is None:
            drive_only.append({"key": key, "name": name, "drive": points})
        else:
            section["drive"] = points
    report["drive_only"] = drive_only
    ShapeReport.model_validate(report)
    if path.read_bytes() != original:
        raise ValueError("shape report changed while preparing comparison")
    publish(report, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shapes", type=Path)
    parser.add_argument("refinement", type=Path)
    args = parser.parse_args()
    attach(args.shapes, json.loads(args.refinement.read_bytes()))


if __name__ == "__main__":
    main()
