import math

import pytest

from conftest import make_8_6
from srmapp.cooling import (LINKED_ROWS, PEAK_ZERO, ROWS, STEADY_ZERO, TORQUE_ROWS, CoolingSetup, coefficients,
                            stack_ask, stack_k)

import numpy as np

from srmapp import thermal as thermal_mod
from srmapp.thermal import (StackPoint, ThermalContext, peak_transient, rate_speed, rate_speed_stack, stack_peak, stack_reaches,
                            stack_steady)
from srmcore.thermal.domain import ThermalDomain
from srmcore.thermal.model import EdgeLink, Lump, LumpLink, ThermalLoad, ThermalProblem, ThermalRunaway
from srmcore.thermal.solve import ThermalSolver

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

    def at(self, rpm, rows):
        return None, type("Net", (), {"problem": make_solver().problem})()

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


class Stub:
    pass


def test_stack_top_rss_of_shortfalls_and_fallback():
    tops = {frozenset(): 10.0, frozenset({"em_torque"}): 9.0, frozenset({"iron"}): 8.0,
            frozenset({"mechanical_loss"}): 10.0}
    s = Stub()
    s.shaft_top = lambda rpm, rows, em: (tops[rows], False)
    t, fb = ThermalContext.stack_top(s, 1.0, 50.0)
    assert t == pytest.approx(10.0 - math.hypot(1.0, 2.0)) and not fb
    s.shaft_top = lambda rpm, rows, em: (tops[rows], rows == frozenset({"iron"}))
    assert ThermalContext.stack_top(s, 1.0, 50.0)[1]


def test_need_zero_none_and_value():
    s = Stub()
    s.covering_stroke = lambda rpm, rows, T: None
    assert ThermalContext.need(s, 1.0, frozenset(), 0.0) == 0.0
    assert ThermalContext.need(s, 1.0, frozenset(), 2.0) is None
    s.covering_stroke = lambda rpm, rows, T: "stroke"
    s._drag_terms = lambda rpm, rows: ("c", "w", "m")
    s._need = lambda c, w, m, T, st: (c, w, m, T, st)
    assert ThermalContext.need(s, 1.0, frozenset(), 2.0) == ("c", "w", "m", 2.0, "stroke")


def test_reaches_caches_and_uses_tolerance(monkeypatch):
    calls = []
    monkeypatch.setattr(thermal_mod, "min_copper_stroke", lambda *a: calls.append(a) or (a[-1] < 5.0 or None))
    s = Stub()
    s._reach = {}
    s.capped, s.ref, s.req, s.hot = "cap", Stub(), Stub(), Stub()
    s.ref.machine, s.req.bus_voltage_v, s.hot.resistance = "mach", 400.0, 0.1
    assert ThermalContext.reaches(s, 1.0, 4.0) is True
    assert ThermalContext.reaches(s, 1.0, 4.0) is True
    assert ThermalContext.reaches(s, 1.0, 6.0) is False
    assert len(calls) == 2
    assert calls[0][-1] == pytest.approx(4.0 * (1 - thermal_mod._TORQUE_TOL))


def _check_req():
    from srmapp.requirements import Requirements
    return Requirements(peak_power_w=628.3, peak_torque_nm=2.0, base_speed_rpm=3000.0, max_speed_rpm=3000.0,
                        continuous_power_w=500.0)


def test_check_holds_on_the_stack_and_fails_on_the_worst_case():
    f = {"iron": 1.3, "liner": 1.2, "contact": 1.1, "em_torque": 1.1}
    ctx = FakeCtx(f)
    ctx.req, ctx.limit = _check_req(), 56.0
    out = thermal_mod.check_requirement(ctx, 1)
    assert out.holds and out.reason == ""
    t = 500.0 / (3000.0 * 2 * math.pi / 60)
    a = A_LOSS * t * t / G                       # the nominal rise; a row's cost is a x (factor - 1)
    s = math.sqrt((a * 0.3) ** 2 + (a * 0.2 + a * 0.1) ** 2 + (a * 0.1) ** 2)
    assert out.continuous_hot_c[0] == pytest.approx(T_COOL + a + s, abs=1e-6)
    assert out.headroom_k == pytest.approx(56.0 - max(out.continuous_hot_c[0], out.peak_hot_c[0]), abs=1e-6)
    worst = thermal_mod.check_requirement(ctx, 1, frozenset(ROWS))
    assert not worst.holds and worst.reason == thermal_mod.HOT_SPOT_ABOVE and worst.headroom_k < 0
    assert thermal_mod.check_requirement(ctx, 1, frozenset()).holds


def test_check_stack_without_a_stroke_is_no_stroke():
    ctx = FakeCtx({"iron": 1.3}, top=1.0)      # the nominal torque already exceeds the reach
    ctx.req, ctx.limit = _check_req(), 56.0
    out = thermal_mod.check_requirement(ctx, 1)
    assert not out.holds and out.reason == thermal_mod.NO_STROKE and out.which == "continuous"
    assert math.isnan(out.hot_c)


def _rate_fake(factors, top=50.0, env=10.0, start=None):
    ctx = FakeCtx(factors, top=top)
    ctx.limit, ctx.req = 140.0, Stub()
    ctx.req.peak_duration_s = 20.0
    return ctx, rate_speed_stack(ctx, 1000.0, env, start)


def test_rate_speed_stack_matches_closed_form():
    f = {"iron": 1.3, "liner": 1.2, "contact": 1.1}
    ctx, (sr, costs) = _rate_fake(f)
    # the costs scale with T^2 (cost_r = A T^2 (F_r - 1) / G), so the stack hot spot is 40 + A T^2 (1/G + K1)
    k1 = stack_k({r: (f.get(r, 1.0) - 1.0) / G for r in ROWS})
    exact = math.sqrt((140.0 - T_COOL) / (A_LOSS * (1 / G + k1)))
    assert sr.continuous_nm == pytest.approx(exact, rel=0.012)
    # the costs are those at the returned continuous torque
    assert costs["iron"] == pytest.approx(A_LOSS * sr.continuous_nm ** 2 * 0.3 / G, rel=1e-6)
    assert set(costs) == set(ROWS)
    assert sr.continuous_hot_spot.temperature_c == pytest.approx(140.0, abs=1.5)


def test_rate_speed_stack_between_nominal_and_worst():
    f = {"iron": 1.3, "liner": 1.2, "contact": 1.1, "cross_wire": 1.2}
    ctx = FakeCtx(f)
    ctx.limit, ctx.req = 140.0, Stub()
    ctx.req.peak_duration_s = 20.0
    run = lambda rows: rate_speed(1000.0, 10.0, 140.0, 20.0, ctx.solver_for(1000.0, rows), ctx.load_at(1000.0, rows))  # noqa: E731
    nom, worst = run(frozenset()), run(frozenset(ROWS))
    sr, _ = rate_speed_stack(ctx, 1000.0, 10.0, None)
    tol = 0.011 * 10.0
    assert worst.continuous_nm - tol <= sr.continuous_nm <= nom.continuous_nm + tol


def test_rate_speed_stack_no_stroke_gives_zero_costs():
    ctx, (sr, costs) = _rate_fake({}, top=0.0)
    assert sr.continuous_nm == 0.0 and costs == {}


def test_stack_top_is_clamped_at_zero():
    tops = {frozenset(): 1.0, frozenset({"em_torque"}): 0.0, frozenset({"iron"}): 0.0, frozenset({"mechanical_loss"}): 1.0}
    s = Stub()
    s.shaft_top = lambda rpm, rows, em: (tops[rows], False)
    assert ThermalContext.stack_top(s, 1.0, 50.0)[0] == 0.0   # hypot(1, 1) > 1


def test_rate_context_wires_stack_to_rated_and_worst_to_the_rest(monkeypatch):
    import types
    from srmapp.thermal import HotSpot, SpeedRating, rate_context

    def mk(tag):
        return SpeedRating(1000.0, 50.0, tag, 2 * tag, HotSpot(100.0, "c"), HotSpot(100.0, "c"), 90.0 + tag, 91.0, 80.0 + tag, 81.0,
                           1, 1)
    calls, stress_t = {}, []

    monkeypatch.setattr(thermal_mod, "rate_speed", lambda *a, **k: mk(30.0) if a[1] == 5.0 else mk(10.0))
    monkeypatch.setattr(thermal_mod, "rate_speed_stack", lambda ctx, rpm, env, start: (calls.setdefault("env", env) and mk(20.0), {r: 1.0 for r in ROWS}))
    monkeypatch.setattr(thermal_mod, "rating_speeds", lambda req, n: [1000.0])
    monkeypatch.setattr(thermal_mod, "mechanical_loss", lambda *a, **k: types.SimpleNamespace(notes=()))
    monkeypatch.setattr(thermal_mod, "load_material", lambda n: types.SimpleNamespace(mechanical=None, density=7600.0))
    monkeypatch.setattr(thermal_mod, "rotor_stress", lambda m, d, mech, rpm, t: stress_t.append(t) or "STRESS")
    ctx = types.SimpleNamespace(
        req=types.SimpleNamespace(base_speed_rpm=1000.0, continuous_power_w=None, peak_duration_s=1.0, boost=None, max_speed_rpm=1000.0, insulation_class="H",
                                  bearing=None),
        machine=types.SimpleNamespace(materials=types.SimpleNamespace(rotor="r", stator="s")), limit=160.0,
        setup=types.SimpleNamespace(placeholder=False), envelope_at=lambda sp: {1000.0: 50.0},
        at=lambda rpm, rows: (types.SimpleNamespace(notes=(), torque_factor=1.0), types.SimpleNamespace(notes=())), strokes={},
        check=lambda: None, solver_for=lambda rpm, rows: None, load_at=lambda rpm, rows: None, domain=None,
        shaft_top=lambda rpm, rows, top: (5.0 if rows else 7.0, False), stack_top=lambda rpm, top: (6.0, False))
    r = rate_context(ctx)
    assert r.nominal[0].continuous_nm == 10.0 and r.worst[0].continuous_nm == 30.0 and r.rated[0].continuous_nm == 20.0
    assert calls["env"] == 6.0 and len(r.shares) == len(ROWS) and r.shares[0].hot_spot_rise_k == 1.0
    assert stress_t == [r.worst[-1].rotor_c]
