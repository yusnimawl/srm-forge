import math
import types

import numpy as np
import pytest

from srmapp import thermal as th
from srmapp.cooling import ROWS
from srmapp.requirements import Requirements

RPM = 3000.0
OMEGA = RPM * 2 * math.pi / 60
FACTOR = 1.1
IRON_FACTOR = 2.0
IRON_CC = 5.0
IRON_W = 100.0
MECH = {False: 10.0, True: 30.0}     # nominal, unfavourable mechanical loss in W


def make(monkeypatch, iron_w=IRON_W, torque_avg=lambda ask: ask, psi_on=0.0):
    ctx = th.ThermalContext.__new__(th.ThermalContext)
    ctx.req = Requirements(peak_power_w=1000.0, peak_torque_nm=3.0, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    ctx.domain = types.SimpleNamespace(triangles=np.zeros((3, 3)))
    ctx.static = ctx.hot = ctx.wire = ctx.machine = None
    ctx.limit = 120.0
    asked = []

    def stroke(rpm, torque):
        asked.append(torque)
        trace = types.SimpleNamespace(torque_avg=torque_avg(torque), psi_on=psi_on)
        return trace, types.SimpleNamespace(iron_w=iron_w(len(asked)) if callable(iron_w) else iron_w)

    ctx.stroke = stroke
    ctx.at = lambda rpm, rows: (types.SimpleNamespace(torque_factor=FACTOR, iron_factor=IRON_FACTOR if "iron" in rows else 1.0,
                                                     iron_factor_continuous=IRON_CC if "iron" in rows else 1.0),
                                types.SimpleNamespace())
    monkeypatch.setattr(th, "mechanical_loss",
                        lambda machine, bearing, rpm, unfavourable: types.SimpleNamespace(total_w=MECH[unfavourable]))
    heats = []
    monkeypatch.setattr(th, "point_heat", lambda *a: heats.append(a) or a)
    monkeypatch.setattr(th, "load_fn", lambda *a: a)
    return ctx, asked, heats


def test_stroke_covers_torque_plus_loss_torque(monkeypatch):
    ctx, asked, heats = make(monkeypatch)
    ctx.load_at(RPM, frozenset())(2.0)
    need = (2.0 + (IRON_W * 1.0 + MECH[False]) / OMEGA) * FACTOR
    assert asked == pytest.approx([2.0 * FACTOR, need])      # a constant loss ends after two strokes
    assert heats[0][8] == 1.0 and heats[0][-1].total_w == MECH[False]      # nominal: iron factor 1, nominal mechanical loss


def test_rated_set_takes_iron_factor_and_high_mechanical_band(monkeypatch):
    ctx, asked, heats = make(monkeypatch)
    ctx.load_at(RPM, frozenset(ROWS))(2.0)
    need = (2.0 + (IRON_W * IRON_FACTOR + MECH[True]) / OMEGA) * FACTOR
    assert asked == pytest.approx([2.0 * FACTOR, need])
    assert heats[0][8] == IRON_FACTOR and heats[0][-1].total_w == MECH[True]


def test_raises_after_the_stroke_cap(monkeypatch):
    ctx, asked, _ = make(monkeypatch, iron_w=lambda n: 100.0 * n, torque_avg=lambda ask: 0.0)   # DRAG_MAX_STROKES strokes
    with pytest.raises(RuntimeError):
        ctx.load_at(RPM, frozenset())(2.0)
    assert len(asked) == th.DRAG_MAX_STROKES


def test_no_stroke_gives_none(monkeypatch):
    ctx, _, _ = make(monkeypatch)
    ctx.stroke = lambda rpm, torque: None
    assert ctx.load_at(RPM, frozenset())(2.0) is None


def test_zero_torque_solves_no_stroke(monkeypatch):
    ctx, asked, _ = make(monkeypatch)
    ctx.load_at(RPM, frozenset())(0.0)
    assert asked == []


def test_secant_converges_where_plain_steps_would_not(monkeypatch):
    k = 0.8      # need(a) = T f + k a: a plain step shrinks the error by 0.8 only
    f, ik = FACTOR, 1.0
    ctx, asked, _ = make(monkeypatch, iron_w=lambda n: 0.0)
    ctx.stroke = lambda rpm, a: (asked.append(a), (types.SimpleNamespace(torque_avg=a, psi_on=0.0),
                                                    types.SimpleNamespace(iron_w=k * a * OMEGA / (f * ik))))[1]
    monkeypatch.setattr(th, "mechanical_loss", lambda *a, **kw: types.SimpleNamespace(total_w=0.0))
    ctx.load_at(RPM, frozenset())(2.0)
    assert len(asked) <= 4 and asked[-1] == pytest.approx(2.0 * f / (1 - k), rel=2e-3)
    plain = 2.0 * f
    for _ in range(th.DRAG_MAX_STROKES):
        plain = 2.0 * f + k * plain
    assert abs(plain - 2.0 * f / (1 - k)) > 2e-3 * 2.0 * f / (1 - k)      # six plain steps would still miss


def test_none_at_a_later_attempt_returns_none(monkeypatch):
    ctx, asked, _ = make(monkeypatch, torque_avg=lambda ask: 0.0)
    real = ctx.stroke
    ctx.stroke = lambda rpm, t: real(rpm, t) if not asked else None
    assert ctx.load_at(RPM, frozenset())(2.0) is None


def test_shaft_top_is_reached_and_stays_within_the_em_top(monkeypatch):
    ctx, asked, _ = make(monkeypatch, iron_w=lambda n: IRON_W)
    em_top = 5.0
    top, fell = ctx.shaft_top(RPM, frozenset(ROWS), em_top)
    assert not fell
    loss = (IRON_W * IRON_FACTOR + MECH[True]) / OMEGA
    assert top == pytest.approx((em_top / FACTOR - loss) * (1 - th.DRAG_TOL))
    asked.clear()
    assert ctx.load_at(RPM, frozenset(ROWS))(top) is not None
    assert max(asked) <= em_top


def test_rate_context_passes_the_shaft_top(monkeypatch):
    ctx, asked, _ = make(monkeypatch)
    em_top = 5.0
    ctx.setup = types.SimpleNamespace(placeholder=False)
    ctx.machine = ctx.limit = None
    ctx.envelope_at = lambda speeds: {rpm: em_top for rpm in speeds}
    ctx.strokes, ctx.check, ctx.solver_for = {}, lambda: None, lambda rpm, rows: None
    monkeypatch.setattr(th, "mechanical_loss", lambda *a, **kw: types.SimpleNamespace(
        total_w=MECH[kw.get("unfavourable", False)], notes=[]))
    ctx.limit = 120.0
    seen = []

    def stop(rpm, envelope, *a, **kw):
        seen.append(envelope)
        raise KeyboardInterrupt

    monkeypatch.setattr(th, "rate_speed", stop)
    with pytest.raises(KeyboardInterrupt):
        th.rate_context(ctx)
    expected, _ = ctx.shaft_top(th.rating_speeds(ctx.req, 6)[0], frozenset(), em_top)
    assert seen[0] == pytest.approx(expected) and seen[0] < em_top / FACTOR - 1e-6


def test_secant_ask_above_the_em_top_falls_back_to_the_plain_step(monkeypatch):
    em_top, share, jump_at = 5.0, 0.1, 0.95 * 5.0
    ctx, asked, _ = make(monkeypatch)
    solved = []

    def stroke(rpm, a):
        if a > em_top:
            return None
        solved.append(a)
        jump = 1.1 if a > jump_at else 1.0     # single pulse to continuous conduction
        return (types.SimpleNamespace(torque_avg=a, psi_on=0.0),
                types.SimpleNamespace(iron_w=share * a * jump * OMEGA / FACTOR))

    ctx.stroke = stroke
    monkeypatch.setattr(th, "mechanical_loss", lambda *a, **kw: types.SimpleNamespace(total_w=0.0))
    top, fell = ctx.shaft_top(RPM, frozenset(), em_top)
    solved.clear()
    assert not fell and ctx.load_at(RPM, frozenset())(top) is not None
    assert max(solved) <= em_top and len(solved) >= 3


NT = 4


def warm_ctx(monkeypatch, a_of=lambda n: np.full((NT, 2), float(n))):
    """A context whose strokes come from a stub `stroke_losses`; `a_of(n)` is the solution of the n-th solve.
    `ctx.coil` is the coil current of the next stroke."""
    ctx = th.ThermalContext.__new__(th.ThermalContext)
    ctx.strokes, ctx.band, ctx.warm = {}, {}, []
    ctx.req = types.SimpleNamespace(bus_voltage_v=400.0, cut_process="unspecified")
    ctx.ref = types.SimpleNamespace(machine=None)
    ctx.hot = types.SimpleNamespace(resistance=1.0)
    ctx.capped, ctx.angles, ctx.tau, ctx.q, ctx.scale = None, None, 1.0, 3, 1.0
    ctx.static, ctx.solver_name, ctx.workers, ctx.cache_dir, ctx.progress = None, "ngsolve", 1, None, None
    ctx.cancel = None
    ctx.wire, ctx.machine, ctx.limit = None, None, 120.0
    ctx.coil = np.tile([1.0, 0.5, 0.0], (NT, 1))
    starts = []
    monkeypatch.setattr(th, "min_copper_stroke", lambda *a: types.SimpleNamespace(current=None))
    monkeypatch.setattr(th, "phase_current_samples", lambda *a: ctx.coil)

    def stub(*args, start=None, **kw):
        starts.append(start)
        return types.SimpleNamespace(fields=types.SimpleNamespace(a=a_of(len(starts)), b_coil="B"), iron_w=1.0)

    monkeypatch.setattr(th, "stroke_losses", stub)
    monkeypatch.setattr(th.dataclasses, "replace", lambda o, **kw: types.SimpleNamespace(**{**vars(o), **kw}))
    return ctx, starts


def run(ctx, scale, torque=None):
    ctx.coil = np.tile([1.0, 0.5, 0.0], (NT, 1)) * scale
    ctx.stroke(RPM, scale if torque is None else torque)


def source(start):
    """The stroke number (the value of the marker array) each angle starts from, None for a cold angle."""
    return [None if r is None else r[0] for r in start]


def test_first_stroke_starts_cold(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch)
    run(ctx, 10.0)
    assert starts[0] is None


def test_nearest_solution_per_angle(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch)
    run(ctx, 10.0)
    run(ctx, 20.0)
    run(ctx, 11.0)
    run(ctx, 19.0)
    assert source(starts[2]) == [1.0] * NT and source(starts[3]) == [2.0] * NT


def test_far_angles_start_cold(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch)
    run(ctx, 10.0)
    run(ctx, 2.0)      # d = 0.8
    assert source(starts[1]) == [None] * NT


def test_zero_current_angles_match(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch)
    ctx.coil = np.zeros((NT, 3))
    ctx.stroke(RPM, 1.0)
    ctx.coil = np.zeros((NT, 3))
    ctx.stroke(RPM, 2.0)
    assert source(starts[1]) == [1.0] * NT


def test_held_solutions_capped(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch)
    for k in range(th.WARM_KEEP + 3):
        run(ctx, 10.0 + 0.01 * k)
    assert len(ctx.warm) == th.WARM_KEEP
    assert ctx.warm[0][1][0, 0] == 4.0 and ctx.warm[-1][1][0, 0] == th.WARM_KEEP + 3


def test_stored_strokes_still_drop_the_solution(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch)
    run(ctx, 10.0)
    run(ctx, 11.0)
    assert all(v[1].fields is None for v in ctx.strokes.values())


def test_held_stroke_keeps_no_fields(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch)
    run(ctx, 10.0)
    (trace, sl), = ctx.strokes.values()
    assert sl.fields is None and sl.ac_parts is None and sl.iron_w == 1.0
    assert ctx.warm[0][1][0, 0] == 1.0          # the warm start still holds the solution


def test_wire_mode_holds_the_ac_parts(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch)
    ctx.wire, ctx.machine = "wire", "machine"
    calls = []
    monkeypatch.setattr(th, "stroke_ac_parts",
                        lambda sl, trace, *a: calls.append((sl.fields.b_coil, a)) or (2.0, 3.0), raising=False)
    run(ctx, 10.0)
    (_, sl), = ctx.strokes.values()
    assert sl.fields is None and sl.ac_parts == (2.0, 3.0)
    assert calls == [("B", (ctx.hot, "wire", "machine", 120.0, RPM))]   # computed on the full stroke, _heat's arguments


def test_cached_stroke_is_stripped_and_not_held_warm(monkeypatch):
    ctx, _ = warm_ctx(monkeypatch, a_of=lambda n: None)     # an npz cache hit carries no node vectors
    run(ctx, 10.0)
    assert ctx.warm == [] and all(v[1].fields is None for v in ctx.strokes.values())


def test_no_trace_holds_none(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch)
    monkeypatch.setattr(th, "min_copper_stroke", lambda *a: None)
    run(ctx, 10.0)
    assert list(ctx.strokes.values()) == [None] and starts == []


def test_cached_stroke_adds_nothing(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch, lambda n: np.ones((NT, 2)) if n == 1 else None)
    run(ctx, 10.0)
    run(ctx, 10.5)
    run(ctx, 10.2)
    assert len(ctx.warm) == 1 and source(starts[2]) == [1.0] * NT


def test_cancel_still_interrupts(monkeypatch):
    ctx, starts = warm_ctx(monkeypatch)
    ctx.cancel = lambda: True
    with pytest.raises(InterruptedError):
        run(ctx, 10.0)
    assert starts == []


def test_continuous_stroke_takes_the_continuous_factor(monkeypatch):
    ctx, asked, heats = make(monkeypatch, psi_on=0.1)
    ctx.load_at(RPM, frozenset(ROWS))(2.0)
    assert asked[1] == pytest.approx((2.0 + (IRON_W * IRON_CC + MECH[True]) / OMEGA) * FACTOR)
    assert heats[0][8] == IRON_CC


def test_continuous_stroke_nominal_set_is_factor_one(monkeypatch):
    ctx, _, heats = make(monkeypatch, psi_on=0.1)
    ctx.load_at(RPM, frozenset())(2.0)
    assert heats[0][8] == 1.0


def test_shaft_top_uses_continuous_factor(monkeypatch):
    ctx, _, _ = make(monkeypatch, psi_on=0.1)
    top, fell_back = ctx.shaft_top(RPM, frozenset(ROWS), 10.0)
    assert not fell_back
    assert top == pytest.approx((10.0 / FACTOR - (IRON_W * IRON_CC + MECH[True]) / OMEGA) * (1 - th.DRAG_TOL))


def loss_ctx(monkeypatch, **kw):
    ctx, asked, heats = make(monkeypatch, **kw)
    ctx.q, ctx.hot = 4, types.SimpleNamespace(resistance=0.1)
    monkeypatch.setattr(th, "point_heat", lambda *a: types.SimpleNamespace(i_rms=10.0, skin_ref_w=2.0, prox_ref_w=3.0))
    return ctx, asked


def test_load_at_unchanged_after_covering_stroke(monkeypatch):
    ctx, asked, _ = make(monkeypatch)
    ctx.load_at(RPM, frozenset())(2.0)
    need = (2.0 + (IRON_W * 1.0 + MECH[False]) / OMEGA) * FACTOR
    assert asked == pytest.approx([2.0 * FACTOR, need])


def test_loss_at_sums_copper_iron_and_mechanical(monkeypatch):
    ctx, _ = loss_ctx(monkeypatch)
    p = ctx.loss_at(RPM, frozenset(ROWS), 2.0)
    assert p.copper_w == pytest.approx(4 * 10.0**2 * 0.1 + 5.0)
    assert p.iron_w == pytest.approx(IRON_W * IRON_FACTOR)
    assert p.mechanical_w == MECH[True]
    assert p.total_w == pytest.approx(p.copper_w + p.iron_w + p.mechanical_w)


def test_loss_at_continuous_stroke_takes_the_continuous_factor(monkeypatch):
    ctx, _ = loss_ctx(monkeypatch, psi_on=1.0)
    assert ctx.loss_at(RPM, frozenset(ROWS), 2.0).iron_w == pytest.approx(IRON_W * IRON_CC)


def test_loss_proxy_speeds_from_base_up(monkeypatch):
    ctx, _ = loss_ctx(monkeypatch)
    ctx.req = Requirements(peak_power_w=1000.0, peak_torque_nm=3.0, base_speed_rpm=3000.0, max_speed_rpm=6000.0,
                           continuous_power_w=500.0)
    out = th.loss_proxy(ctx, n_speeds=6)
    assert list(out) == [3000.0, 4000.0, 5000.0, 6000.0]
    for rpm, p in out.items():
        assert p.torque_nm == pytest.approx(500.0 / (rpm * 2 * math.pi / 60))


def test_loss_proxy_without_continuous_power_is_empty(monkeypatch):
    ctx, asked = loss_ctx(monkeypatch)
    assert th.loss_proxy(ctx) == {} and asked == []


def test_loss_proxy_no_stroke_gives_none(monkeypatch):
    ctx, _ = loss_ctx(monkeypatch)
    ctx.req = Requirements(peak_power_w=1000.0, peak_torque_nm=3.0, base_speed_rpm=3000.0, max_speed_rpm=6000.0,
                           continuous_power_w=500.0)
    ctx.stroke = lambda rpm, torque: None
    assert set(th.loss_proxy(ctx).values()) == {None}
