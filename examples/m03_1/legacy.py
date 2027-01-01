"""Reproduce the archived H-7.0 vehicle estimates from published torque tables.

The model follows the original shift-check compare.py. Its nominal shaft
torque, level road, and full request assumptions are specific to that check.
"""

import math
from bisect import bisect_right

from .common import ROOT, D, require, sha, table

_SHIFTS = D / "shift-check/shifts.csv"
_SAMPLE_COUNTS = {"refined": 77, "coupled": 7}
_WHEEL_RPM_PER_KMH = 1326 / 150
_MASS_KG = 300
_ROLLING_DECEL = 9.81 * 0.015
_DRAG_DECEL_PER_SPEED_SQUARED = 0.5 * 1.2 * 0.55 / _MASS_KG
_DRIVE_EFFICIENCY = 0.93
_LIMIT_RPM = 20_000
_STEP_KMH = 0.025
_MILESTONES = ("t50_90_s", "speed10_kmh", "t50_150_s")

# The archive prints full-precision floats from the same integration step.
# 1e-8 absolute in each CSV field's units allows for floating-point rounding.
# The original report allows 0.001 s or km/h for the half-step comparison.
_ARCHIVE_ABS_TOL = 1e-8
_HALF_STEP_ABS_TOL = 0.001


def curve(name):
    """Return ordered samples as {motor rpm: nominal shaft torque in N·m}."""
    require(name in _SAMPLE_COUNTS, f"unknown legacy torque curve {name!r}")
    rows = [
        r for r in table(D / f"{name}.csv") if r["id"] == "H-7.0" and r["bus"] == "295"
    ]
    if name == "coupled":
        # Largest position count wins at duplicate rpm, including 104 at 14,000.
        rows = sorted(
            (r for r in rows if r["valid"] == "True" and r["gate"] != "unresolved"),
            key=lambda r: int(r["count"]),
        )
    points = {float(r["rpm"]): float(r["shaft_nm"]) for r in rows}
    require(
        len(points) == _SAMPLE_COUNTS[name]
        and all(math.isfinite(rpm) and math.isfinite(nm) for rpm, nm in points.items()),
        f"invalid legacy torque samples for {name}",
    )
    return dict(sorted(points.items()))


def _coast(speed_kmh, duration_s):
    # Integrate dv/dt = -a - b v², with v in m/s. A negative duration reverses it.
    a, b = _ROLLING_DECEL, _DRAG_DECEL_PER_SPEED_SQUARED
    angle = math.atan(speed_kmh / 3.6 * math.sqrt(b / a)) - duration_s * math.sqrt(
        a * b
    )
    return 3.6 * math.sqrt(a / b) * math.tan(angle)


def _torque(points, speeds, rpm):
    require(speeds[0] <= rpm <= speeds[-1] and rpm < _LIMIT_RPM, "outside legacy curve")
    index = min(len(speeds) - 1, bisect_right(speeds, rpm))
    low, high = speeds[index - 1 : index + 1]
    return points[low] + (points[high] - points[low]) * (rpm - low) / (high - low)


def _simulate(name, points, gears, variant, step_kmh):
    low, high, shift_kmh = gears
    label, scale, interruption_s = variant
    rpm_per_kmh = _WHEEL_RPM_PER_KMH * scale
    radius_m = 30 / (math.pi * 3.6 * rpm_per_kmh)
    speeds = tuple(points)
    pre_rpm = rpm_per_kmh * shift_kmh * low if shift_kmh is not None else None
    after_coast = _coast(shift_kmh, interruption_s) if shift_kmh is not None else None
    receiving_rpm = (
        rpm_per_kmh * after_coast * high if after_coast is not None else None
    )
    top_rpm = 150 * rpm_per_kmh * high

    speed, elapsed = 50.0, 0.0
    time_90 = speed_10 = None
    legs = [(high, 150)] if shift_kmh is None else [(low, shift_kmh), (high, 150)]
    for gear, target_speed in legs:
        ceiling = min(target_speed, speeds[-1] / (rpm_per_kmh * gear))
        if ceiling < speed or rpm_per_kmh * gear * speed < speeds[0]:
            break
        while speed < ceiling - 1e-9:
            increment = min(step_kmh, ceiling - speed)
            midpoint = speed + increment / 2
            torque = _torque(points, speeds, rpm_per_kmh * gear * midpoint)
            force = torque * gear * _DRIVE_EFFICIENCY / radius_m
            acceleration = (
                force / _MASS_KG
                - _ROLLING_DECEL
                - _DRAG_DECEL_PER_SPEED_SQUARED * (midpoint / 3.6) ** 2
            )
            require(acceleration > 0, "legacy estimate cannot accelerate")
            duration = increment / (3.6 * acceleration)
            if speed < 90 <= speed + increment:
                time_90 = elapsed + duration * (90 - speed) / increment
            if elapsed <= 10 < elapsed + duration:
                speed_10 = speed + increment * (10 - elapsed) / duration
            speed += increment
            elapsed += duration
        # Preserve earlier milestones if an upper part of the path lacks coverage.
        if ceiling < target_speed - 1e-9:
            break
        if target_speed == shift_kmh:
            if elapsed <= 10 < elapsed + interruption_s:
                speed_10 = _coast(target_speed, 10 - elapsed)
            speed = after_coast
            elapsed += interruption_s

    return {
        "curve": name,
        "low": low,
        "high": high,
        "variant": label,
        "wheel_rpm_150": 150 * rpm_per_kmh,
        "delay_s": interruption_s if shift_kmh is not None else None,
        "shift_kmh": shift_kmh,
        "after_coast_kmh": after_coast,
        "pre_rpm": pre_rpm,
        "receiving_rpm": receiving_rpm,
        "rpm150": top_rpm,
        "pre_margin_rpm": _LIMIT_RPM - pre_rpm if pre_rpm is not None else None,
        "receiving_margin_rpm": (
            _LIMIT_RPM - receiving_rpm if receiving_rpm is not None else None
        ),
        "margin150_rpm": _LIMIT_RPM - top_rpm,
        "overspeed_shift": pre_rpm >= _LIMIT_RPM if pre_rpm is not None else None,
        "overspeed150": top_rpm >= _LIMIT_RPM,
        # The archive reports upper curve coverage and overspeed as separate flags.
        "covered_shift": pre_rpm <= speeds[-1] if pre_rpm is not None else None,
        "covered150": top_rpm <= speeds[-1],
        "t50_90_s": time_90,
        "speed10_kmh": speed_10,
        "t50_150_s": elapsed if speed >= 150 - 1e-9 else None,
    }


def reproduce():
    """Verify every archived field and return calculated rows and error statistics."""
    # Reverse the nominal interruption to place 18 → 14.3 at the archived H point.
    matched_shift = _coast(14_851.2 / (14.3 * _WHEEL_RPM_PER_KMH), -0.25)
    gears = [
        (15, 15, None),
        (20, 15, 112),
        (18, 14, 118),
        (14.3, 14.3, None),
        (18, 14.3, matched_shift),
    ]
    variants = [
        ("nominal", 1, 0.25),
        ("wheel-1%", 0.99, 0.25),
        ("wheel+1%", 1.01, 0.25),
        ("fast", 1, 0.10),
        ("slow", 1, 0.50),
    ]
    archived = table(_SHIFTS)
    rows = []
    archive_errors = {}
    half_step_errors = dict.fromkeys(_MILESTONES, 0.0)
    missing = {}
    curves = {name: curve(name) for name in _SAMPLE_COUNTS}
    scenarios = [
        (name, gearing, variant)
        for name in curves
        for gearing in gears
        for variant in (variants[:3] if gearing[2] is None else variants)
    ]
    require(
        len(archived) == len(scenarios) == 42, "expected 42 archived shift scenarios"
    )
    for (name, gearing, variant), reference in zip(scenarios, archived, strict=True):
        row = _simulate(name, curves[name], gearing, variant, _STEP_KMH)
        fine = _simulate(name, curves[name], gearing, variant, _STEP_KMH / 2)
        context = f"{name} {gearing[:2]} {variant[0]}"
        require(row.keys() == reference.keys(), f"{context}: archive columns differ")
        for field, value in row.items():
            expected = reference[field]
            require(
                (value is None) == (expected == ""), f"{context}: {field} availability"
            )
            if value is None:
                missing[field] = missing.get(field, 0) + 1
            elif isinstance(value, (str, bool)):
                require(
                    str(value) == expected,
                    f"{context}: {field} is {value}, expected {expected}",
                )
            else:
                error = abs(value - float(expected))
                require(
                    error <= _ARCHIVE_ABS_TOL,
                    f"{context}: {field} archive error {error:g}",
                )
                archive_errors[field] = max(archive_errors.get(field, 0.0), error)
        for field in _MILESTONES:
            require(
                (row[field] is None) == (fine[field] is None),
                f"{context}: {field} half-step availability",
            )
            if row[field] is not None:
                error = abs(row[field] - fine[field])
                require(
                    error < _HALF_STEP_ABS_TOL,
                    f"{context}: {field} half-step error {error:g}",
                )
                half_step_errors[field] = max(half_step_errors[field], error)
        rows.append(row)
    return {
        "scenario_count": len(rows),
        "rows": rows,
        "input_sha256": {
            str(p.relative_to(ROOT)): sha(p)
            for p in (_SHIFTS, D / "refined.csv", D / "coupled.csv")
        },
        "archive_abs_tol": _ARCHIVE_ABS_TOL,
        "archive_max_abs_error_by_field": archive_errors,
        "half_step_abs_tol": _HALF_STEP_ABS_TOL,
        "half_step_max_abs_error_by_field": half_step_errors,
        "step_kmh": _STEP_KMH,
        "missing_count_by_field": missing,
    }
