import math

import numpy as np
import pytest

from srmapp.cooling import ROWS, stack_k
from srmapp.thermal import StackPoint, peak_transient, stack_peak, stack_reaches, stack_steady
from srmcore.thermal.domain import ThermalDomain
from srmcore.thermal.model import EdgeLink, Lump, LumpLink, ThermalLoad, ThermalProblem, ThermalRunaway
from srmcore.thermal.solve import ThermalSolver

T_COOL, G, A_LOSS = 40.0, 2.0, 5.0


def make_solver(g=G, cap=1.0):
    nodes = np.array([[0, 0], [1e-2, 0], [2e-2, 0], [0, 1e-2], [1e-2, 1e-2], [2e-2, 1e-2]], float)
    tri = np.array([[0, 1, 4], [0, 4, 3], [1, 2, 5], [1, 5, 4]])
    kind = np.array(["stator_iron", "stator_iron", "rotor_iron", "rotor_iron"])
    dom = ThermalDomain(nodes, tri, kind, np.array([0, 1]), np.array([2, 3]), {}, np.zeros((0, 2), int),
                        np.zeros((0, 2), int), np.zeros((0, 2), int))
    m = len(tri)
    p = ThermalProblem(dom, np.full(m, 20.0), np.full(m, 1e6), 0.1,
                       (Lump("hot", capacity=cap, hot_spot=True), Lump("cool", fixed_c=T_COOL)),
                       (LumpLink("hot", "cool", g), EdgeLink(np.array([[0, 1], [1, 2]]), "cool", 100.0)))
    return ThermalSolver(p)


def loss_fn(power):
    return lambda _t: ThermalLoad(np.zeros(4), {"hot": power})


class FakeCtx:
    """need = T x (1.1 with em_torque) + 0.2 with iron; reach up to `top` N·m of EM torque."""

    def __init__(self, factors, top=50.0, runaway_row=None, cap=1.0):
        self.f, self.top, self.runaway_row, self.cap = factors, top, runaway_row, cap

    def _g(self, rows):
        return G / math.prod(self.f.get(r, 1.0) for r in rows)

    def solver_for(self, rpm, rows):
        return lambda: make_solver(g=self._g(rows), cap=self.cap)

    def load_at(self, rpm, rows):
        def load(T):
            if self.need(rpm, rows, T) is None:
                return None
            if self.runaway_row in rows:
                def boom(_t):
                    raise ThermalRunaway("runaway")
                return boom
            return loss_fn(A_LOSS * T * T)
        return load

    def need(self, rpm, rows, T):
        n = T * (1.1 if "em_torque" in rows else 1.0) + (0.2 if "iron" in rows else 0.0)
        return n if n <= self.top else None

    def reaches(self, rpm, em):
        return em <= self.top


def test_steady_costs_and_stack():
    p = stack_steady(FakeCtx({"iron": 1.3, "liner": 1.2, "contact": 1.1}), 1000.0, 2.0)
    assert p.costs["iron"] == pytest.approx(A_LOSS * 4 * 0.3 / G, rel=1e-6)
    assert p.costs["liner"] == pytest.approx(A_LOSS * 4 * 0.2 / G, rel=1e-6)
    assert set(p.costs) == set(ROWS)
    # the two linked rows are summed before the RSS
    assert p.stack_k == pytest.approx(stack_k(p.costs))
    assert p.stack_k > math.hypot(p.costs["liner"], p.costs["contact"])
    assert p.hot.temperature_c == pytest.approx(T_COOL + A_LOSS * 4 / G + p.stack_k, rel=1e-6)
    # these two cannot move a steady hot spot (F3), so they are not solved
    assert p.costs["thermal_mesh"] == p.costs["end_winding_model"] == 0.0
    assert "thermal_mesh" not in p.states and "end_winding_model" not in p.states


def test_reach_is_stack_of_asks():
    # asks at T = 10: em_torque 11, iron 10.2, mechanical 10; stack ask = 10 + hypot(1, 0.2) = 11.02
    f = {"iron": 1.1}
    assert stack_reaches(FakeCtx(f, top=11.1), 1.0, 10.0)
    assert stack_steady(FakeCtx(f, top=11.1), 1.0, 10.0) is not None
    # above the stack ask: every single ask exists, the stack does not
    assert stack_steady(FakeCtx(f, top=11.01), 1.0, 10.0) is None
    # below the largest single ask
    assert FakeCtx(f, top=10.5).need(1.0, frozenset({"em_torque"}), 10.0) is None
    assert stack_steady(FakeCtx(f, top=10.5), 1.0, 10.0) is None
    assert stack_reaches(FakeCtx(f, top=0.0), 1.0, 0.0)


def test_peak_matches_direct_transients():
    ctx = FakeCtx({"iron": 1.3, "liner": 1.2, "em_torque": 1.5}, cap=50.0)
    s = stack_steady(ctx, 1.0, 1.0)
    pk = stack_peak(ctx, 1.0, 3.0, s, 20.0)
    direct = {}
    for r in ["", *[r for r in ROWS if r != "thermal_mesh"]]:
        rows = frozenset({r}) if r else frozenset()
        start = s.states.get(r, s.nominal) if r else s.nominal
        direct[r] = peak_transient(ctx.solver_for(1.0, rows)(), start, ctx.load_at(1.0, rows)(3.0), 20.0)[2].temperature_c
    costs = {r: max(0.0, direct.get(r, direct[""]) - direct[""]) if r in direct else 0.0 for r in ROWS}
    assert pk.stack_k == pytest.approx(stack_k(costs), rel=1e-9)
    assert pk.hot.temperature_c == pytest.approx(direct[""] + stack_k(costs), rel=1e-9)
    assert pk.costs["thermal_mesh"] == 0.0 and pk.steps >= 1
    assert isinstance(pk, StackPoint)


def test_runaway_propagates():
    with pytest.raises(ThermalRunaway):
        stack_steady(FakeCtx({}, runaway_row="iron"), 1.0, 2.0)
