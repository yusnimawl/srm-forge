"""Torque ripple from a torque trace: the one function the report, the coupled stroke and the study goals share."""
import math

import numpy as np
import pytest

from srmapp import report
from srmapp.drive import coupled
from srmapp.drive import ripple as rp


def test_flat_stroke_has_no_ripple():
    assert rp.ripple(np.full(60, 3.5)) == 0.0
    # one phase carrying the torque over its quarter of the pitch: the four phases sum to a flat line
    assert rp.torque_ripple(np.repeat([2.0, 0.0, 0.0, 0.0], 15), 4) == 0.0


def test_square_stroke_has_its_known_ripple():
    # 4 high samples at 3, 4 low at 1: mean 2, peak to peak 2
    assert rp.ripple(np.array([3.0] * 4 + [1.0] * 4)) == pytest.approx(1.0)
    # phase A on for 1 of 8 samples, two phases: the sum is 2 on 2 samples, 0 on 6, mean 0.5
    assert rp.torque_ripple(np.array([2.0, 0, 0, 0, 0, 0, 0, 0]), 2) == pytest.approx(4.0)


def test_non_positive_mean():
    assert math.isnan(rp.ripple(np.array([1.0, -1.0])))
    assert rp.torque_ripple(np.zeros(8), 2) is None


def test_report_and_coupled_stroke_share_the_functions():
    assert report.torque_ripple is rp.torque_ripple
    assert coupled.ripple is rp.ripple
