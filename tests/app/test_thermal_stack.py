import math

import pytest

from conftest import make_8_6
from srmapp.cooling import (LINKED_ROWS, PEAK_ZERO, ROWS, STEADY_ZERO, TORQUE_ROWS, CoolingSetup, coefficients,
                            stack_ask, stack_k)

DIAG = {"iron": 18.4, "liner": 11.3, "em_torque": 10.4, "contact": 9.5, "mechanical_loss": 2.0,
        "lamination_k": 1.9, "cross_wire": 1.2, "air_gap": 0.0, "cooling_h": 0.0}   # runs/rated-row-diagnosis-k17


def test_stack_of_the_6_4_finalist():
    s = stack_k(DIAG)
    assert s == pytest.approx(math.sqrt(18.4**2 + 20.8**2 + 10.4**2 + 2.0**2 + 1.9**2 + 1.2**2))
    assert s == pytest.approx(29.81, abs=0.01)
    assert 46.0 - s == pytest.approx(16.2, abs=0.05)


def test_linked_rows_add_before_the_square():
    assert stack_k({"liner": 3.0, "contact": 4.0}) == pytest.approx(7.0)
    assert stack_k({"liner": 3.0, "iron": 4.0}) == pytest.approx(5.0)
    assert stack_k({}) == 0.0
    assert all(set(g) <= set(ROWS) for g in LINKED_ROWS) and set(TORQUE_ROWS) <= set(ROWS)


def test_stack_ask_is_at_least_every_single_ask():
    a = stack_ask(10.0, {"em_torque": 11.0, "iron": 10.4, "mechanical_loss": 9.9})
    assert a == pytest.approx(10.0 + math.sqrt(1.0 + 0.16))
    assert a >= 11.0


def test_zero_rows_change_no_coefficient_they_could_not():
    m = make_8_6()
    base = coefficients(CoolingSetup(), m, 3000.0, frozenset(), None)
    mesh = coefficients(CoolingSetup(), m, 3000.0, frozenset({"thermal_mesh"}), None)
    ends = coefficients(CoolingSetup(), m, 3000.0, frozenset({"end_winding_model"}), None)
    strip = lambda c, **kw: {**vars(c), "notes": (), **kw}                     # noqa: E731
    assert strip(mesh) == strip(base)
    assert strip(ends, end_capacity_factor=1.0) == strip(base) and ends.end_capacity_factor > 1.0
    assert "thermal_mesh" in STEADY_ZERO & PEAK_ZERO and "end_winding_model" in STEADY_ZERO - PEAK_ZERO


def test_costs_are_one_sided_and_names_checked():
    assert stack_k({"iron": -3.0}) == 0.0
    assert stack_k({"liner": -3.0, "contact": 4.0}) == pytest.approx(4.0)
    with pytest.raises(ValueError):
        stack_k({"nope": 1.0})
    with pytest.raises(ValueError):
        stack_ask(10.0, {"liner": 11.0})


def test_every_row_is_in_exactly_one_group():
    for r in ROWS:
        assert stack_k({r: 2.0}) == pytest.approx(2.0)
    assert stack_k({r: 1.0 for r in ROWS}) == pytest.approx(math.sqrt(len(ROWS) - 2 + 4))
