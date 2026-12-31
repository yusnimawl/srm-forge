"""Clock-only sensitivity of reuse among the excluded R41 windows."""

import csv
from collections import defaultdict
from fractions import Fraction
from math import fsum
from pathlib import Path

import numpy as np

from ..r41.coverage import BASE, CFG, PERIOD, mask

SECTIONS = BASE / "m01-r41/sections.csv"
SPANS_US = (0, 0.5, 1, 2, 5, 50)
PITCH_NS = 10**10 / Fraction(str(CFG["config"]["rpm"]))
HISTORY = 11


def section_signature(
    start_ns: Fraction, shift_pitches: int, offset_cycles: Fraction
) -> tuple[Fraction, bytes]:
    """Return the ADC age and masks from the oldest sample to the next one."""
    start = start_ns + shift_pitches * PITCH_NS
    phase = (Fraction(PERIOD, 2) - offset_cycles * PERIOD) % PERIOD
    age = (start - phase) % PERIOD
    latest = int(start - age)
    samples = latest + PERIOD * np.arange(1 - HISTORY, 2)
    return age, mask(samples).tobytes()


def minimum_groups(ages_ns: list[Fraction], span_ns: int) -> int:
    """Cover sorted ages by the fewest intervals of the given linear span."""
    first = None
    groups = 0
    for age in sorted(ages_ns):
        if first is None or age - first > span_ns:
            # Starting at the earliest uncovered age extends as far as possible.
            first = age
            groups += 1
    return groups


def clock_sensitivity(sections_path: Path = SECTIONS) -> dict:
    """Count groups by allowed ADC age span and sum one section width per group."""
    buckets = defaultdict(list)
    with sections_path.open(newline="") as source:
        for row in csv.DictReader(source):
            if Fraction(row["partition_ns"]) != 20000 or row["both_excluded"] != "True":
                continue
            start = Fraction(row["start_ns"])
            age, masks = section_signature(
                start, int(row["shift_pitches"]), Fraction(row["offset"])
            )
            buckets[(start, float(row["span_ns"]), masks)].append(age)

    result = {}
    for span_us in SPANS_US:
        counts = [
            (minimum_groups(ages, int(span_us * 1000)), width)
            for (_, width, _), ages in buckets.items()
        ]
        result[span_us] = {
            "groups": sum(count for count, _ in counts),
            "weighted_ns": fsum(count * width for count, width in counts),
        }
    return result
