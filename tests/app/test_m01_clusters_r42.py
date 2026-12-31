from fractions import Fraction

import numpy as np
import pytest

from examples.converter.r33.replay import command
from examples.converter.r41.coverage import CFG
from examples.converter.r42.clocks import (
    clock_sensitivity,
    minimum_groups,
    section_signature,
)


def test_minimum_groups_uses_full_linear_span():
    ages = list(map(Fraction, (49_999, 800, 0, 1_500, 1_000, 800)))
    assert [minimum_groups(ages, s) for s in (0, 1_000, 2_000, 50_000)] == [5, 3, 2, 1]
    assert minimum_groups([], 0) == 0


@pytest.mark.parametrize(
    ("offset", "latest"),
    [(0, 2_375_000), (0.25, 2_362_500), (0.5, 2_400_000), (0.75, 2_387_500)],
)
def test_mask_history_uses_absolute_samples_and_next_mask(offset, latest):
    age, history = section_signature(Fraction(825_000), 3, Fraction(offset))
    assert age == 825_000 + 3 * Fraction(50_000_000_000, 94_809) - latest
    expected = np.array(
        [
            command(t * 1e-9, np.zeros(4), np.zeros(4), CFG)[0] >= 0
            for t in range(latest - 500_000, latest + 50_001, 50_000)
        ]
    )
    assert history == expected.tobytes()


def test_adc_sample_at_section_start_has_zero_age():
    assert section_signature(Fraction(825_000), 0, Fraction(0))[0] == 0
    assert section_signature(Fraction(824_999), 0, Fraction(0))[0] == 49_999


def test_clock_sensitivity_for_public_r41_exclusions():
    assert clock_sensitivity() == {
        0: {"groups": 574, "weighted_ns": 11_480_000},
        0.5: {"groups": 202, "weighted_ns": 4_040_000},
        1: {"groups": 109, "weighted_ns": 2_180_000},
        2: {"groups": 62, "weighted_ns": 1_240_000},
        5: {"groups": 39, "weighted_ns": 780_000},
        50: {"groups": 30, "weighted_ns": 600_000},
    }
