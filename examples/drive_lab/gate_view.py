"""Publish only checked pairs. The original stack samples and retuned 355 V study stay intact."""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from examples.shape_lab.study import publish
from srmweb.shape_report import BikeGatePair, BikeGatePoint, ShapeReport

from .block_a import BUSES, KEYS, MANIFEST, OMEGA, REQUEST_W, RPM, checked
from .gate_check import balance, in_window, matched_pair, outcome, profile
from .match import common_step
from .refine import SAMPLES
from .run_block_a import EVIDENCE


def select_gate(rows, key, bus, ceiling):
    """Use the highest supported full-current result, independently of losses."""
    candidates = (
        row
        for row in rows
        if row["key"] == key
        and row["bus_v"] == bus
        and row["control"]["target_w"] == REQUEST_W
        and row["control"]["cap_a"] == ceiling
        and outcome(row["shaft_w"], row["valid"], REQUEST_W) != "unresolved"
    )
    return max(candidates, key=lambda r: min(r["shaft_w"]), default=None)


def select_match(rows, key, bus, target):
    """A retuned stroke can qualify at any common target, including 30 kW."""
    candidates = (
        row
        for row in rows
        if row["key"] == key
        and row["bus_v"] == bus
        and row["control"]["target_w"] == target
        and in_window(row["shaft_w"], row["valid"], target)
    )
    return min(candidates, key=lambda r: r["total_loss_w"], default=None)


def point(row, spec):
    t = np.asarray(row["torque_nm"])
    dense = [row["steps_360"], row["steps_720"]]
    drag = row["mechanical_w"]
    iron = sum(row["regions_w"].values())
    p = [float(t.mean() * OMEGA), *(d["loop_w"] for d in dense)]
    check = balance(p, iron, drag, dense[1]["dc_w"])
    if (
        row["reference_hash"] != spec["reference_design_hash"]
        or row["rpm"] != RPM
        or t.shape != (SAMPLES,)
        or not row["settled"]
        or not all(d["valid"] for d in dense)
        or not np.allclose(row["shaft_w"], check["shaft_w"], atol=1e-6, rtol=0)
        or not math.isclose(row["total_loss_w"], check["total_loss_w"])
    ):
        raise ValueError("invalid settled stroke or power balance")
    metrics = profile(t, (row["control"]["target_w"] + iron + drag) / OMEGA)
    return BikeGatePoint(
        shaft_w=check["shaft_w"][0],
        spread_w=np.ptp(p),
        dc_w=dense[1]["dc_w"],
        iron_w=iron,
        mechanical_w=drag,
        peak_a=max(d["device_a"] for d in dense),
        j_rms=max(d["max_j_a_mm2"] for d in dense),
        ripple=row["ripple"],
        rms_ac_nm=metrics["rms_ac_nm"],
        mean_error_nm=metrics["mean_error_nm"],
        torque_nm=t.tolist(),
    )


def pairs(results):
    if results["manifest_sha256"] != MANIFEST:
        raise ValueError("wrong study")
    specs = json.loads(checked(EVIDENCE / "manifest.json", MANIFEST))["cases"]
    attempts = results["attempts"]

    def pair(bus, target, rows, *, matched):
        a, b = [point(r, specs[k]) for r, k in zip(rows, KEYS, strict=True)]
        return BikeGatePair(bus_v=bus, target_w=target, open_slot=a, field_cut=b, matched=matched).model_dump()

    data = []
    for bus in BUSES:
        peaks = [select_gate(attempts, key, bus, specs[key]["current_ceiling_a"]) for key in KEYS]
        if not all(peaks):
            raise ValueError(f"incomplete {bus} V check")
        data.append(pair(bus, REQUEST_W, peaks, matched=False))
        target = common_step(*peaks)
        rows = [select_match(attempts, key, bus, target) for key in KEYS]
        if all(rows) and matched_pair(*rows, target):
            data.append(pair(bus, target, rows, matched=True))
    return data


def attach(path, results):
    before = path.read_bytes()
    report = json.loads(before)
    if report["state"] != "finished":
        raise ValueError("expected finished shape study")
    report["bike_gate"] = pairs(results)
    for section in report["sections"]:
        section["notes"] = [note for note in section.get("notes", []) if not note.startswith("Block A ·")]
    ShapeReport.model_validate(report)
    if path.read_bytes() != before:
        raise ValueError("shape study changed")
    publish(report, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    attach(args.snapshot, json.loads(args.results.read_bytes()))
