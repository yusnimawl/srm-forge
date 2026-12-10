import dataclasses
import time

import pytest
from conftest import make_8_6
from pydantic import ValidationError

from srmapp import thermal
from srmapp.case import CaseInputs, FixedWinding, evaluate_design
from srmapp.evaluate import _boost_fields
from srmapp.requirements import Boost, Requirements
from srmapp.thermal import BRACKET_REL, rate
from srmcore.model.design import Design, MeshSettings, RegionMaterials

WIRE = dict(kind="round", diameter=1.0e-3, outer_diameter=1.08e-3)
IRON = RegionMaterials(stator="10JNEX900", rotor="10JNEX900")
DESIGN = Design(machine=make_8_6(materials=IRON, lamination_thickness=1.0e-4), mesh=MeshSettings(preset="screening"))
BASE = dict(peak_power_w=628.0, peak_torque_nm=3.0, base_speed_rpm=2000.0, max_speed_rpm=6000.0, wires=[WIRE],
            phase_current_a=20.0, continuous_power_w=100.0)
BOOST = Boost(power_w=1500.0, bus_voltage_v=500.0, duration_s=30.0)   # normal peak_duration_s default is 30 s


def test_boost_above_max_bus_voltage_refused():
    with pytest.raises(ValidationError, match="boost.bus_voltage_v"):
        Requirements(**BASE, max_bus_voltage_v=450.0, boost=BOOST)
    Requirements(**BASE, max_bus_voltage_v=500.0, boost=BOOST)
    with pytest.raises(ValidationError):
        Boost(power_w=0.0, bus_voltage_v=355.0, duration_s=10.0)


@pytest.fixture(scope="module")
def cache_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("boost")


def _inputs(**kw):
    return CaseInputs(requirements=Requirements(**BASE, **kw), design=DESIGN,
                      winding=FixedWinding(turns=24, strands=1, paths=1, wire=0))


@pytest.fixture(scope="module")
def evaluated(cache_dir):
    inputs = _inputs(boost=BOOST)
    ev = evaluate_design(inputs, cache_dir=cache_dir, thermal=False)
    assert ev.status == "ok"
    return inputs, ev


@pytest.fixture(scope="module")
def boosted(evaluated, cache_dir):
    voltages = []
    real = thermal.min_copper_stroke

    def spy(result, machine, bus_voltage, *a, **k):
        voltages.append(bus_voltage)
        return real(result, machine, bus_voltage, *a, **k)

    thermal.min_copper_stroke = spy
    try:
        t = time.time()
        r = rate(*evaluated, n_angles=12, n_speeds=1, cache_dir=cache_dir)
        print(f"boosted rating wall {time.time() - t:.0f} s")
    finally:
        thermal.min_copper_stroke = real
    return r, voltages


def test_rating_boost_defaults_empty():
    from srmapp.thermal import Rating
    f = {x.name: x for x in dataclasses.fields(Rating)}
    assert f["boost"].default == () and f["boost_nominal"].default == ()


@pytest.mark.slow
def test_boost_rating(boosted):
    r, voltages = boosted
    assert [b.rpm for b in r.boost] == [s.rpm for s in r.rated] == [b.rpm for b in r.boost_nominal]
    for b, n, p in zip(r.boost, r.boost_nominal, r.rated):
        assert b.power_w == pytest.approx(b.torque_nm * b.rpm * 3.14159265358979 / 30)
        assert b.torque_nm <= n.torque_nm + BRACKET_REL * n.torque_nm + 1e-9 or n.torque_nm == 0
        # higher voltage and equal duration: never less torque than the normal peak (bracket tolerance)
        assert b.torque_nm >= p.peak_nm * (1 - 2 * BRACKET_REL)
        assert b.binding in ("heat", "current", "voltage")
    assert {500.0, 400.0} <= set(voltages)
    assert any("estimate" in n for n in r.notes)


@pytest.mark.slow
def test_boost_fields_follow_the_requirement(boosted):
    r, _ = boosted
    req = _inputs(boost=BOOST).requirements
    low = min(b.power_w for b in r.boost if b.rpm >= req.base_speed_rpm)
    got = _boost_fields(r, req, 2.0)
    assert got["boost_min_kw"] == pytest.approx(low / 1000) and got["boost_kw_per_kg"] == pytest.approx(low / 2000)
    assert got["boost_meets"] == (low >= BOOST.power_w)
    assert got["boost_binding"] == min(r.boost, key=lambda b: b.power_w).binding
    hi = req.model_copy(update={"boost": Boost(power_w=low * 2, bus_voltage_v=500.0, duration_s=30.0)})
    assert _boost_fields(r, hi, 2.0)["boost_meets"] is False


def test_no_boost_fields_by_default():
    assert _boost_fields(None, _inputs().requirements, 1.0) == {}


# ---- fast tests on stub contexts -------------------------------------------------------------------------------
import types  # noqa: E402

import numpy as np  # noqa: E402

from srmapp.thermal import HotSpot, ThermalRunaway, _rate_boost  # noqa: E402

LIMIT_C, I_LIM = 160.0, 100.0


def _stubs(monkeypatch, *, t_lim, top_current=100.0, shaft=10.0, steady_error=None, top_stroke=True, fell=False, stack_error=None):
    """A boost pass on stub contexts: the 'load' is the torque, the hot spot rises 10 K per N.m above `t_lim`."""
    stroke = (types.SimpleNamespace(current=np.array([0.0, top_current])), None) if top_stroke else None
    solver = types.SimpleNamespace(steady=lambda load: (_ for _ in ()).throw(steady_error) if steady_error else "state")
    ctx = types.SimpleNamespace(w=types.SimpleNamespace(current=I_LIM), load_at=lambda rpm, rows: (lambda t: t),
                                solver_for=lambda rpm, rows: (lambda: solver))
    bctx = types.SimpleNamespace(req=types.SimpleNamespace(peak_duration_s=10.0), limit=LIMIT_C, stroke=lambda rpm, t: stroke,
                                 load_at=lambda rpm, rows: (lambda t: t), solver_for=lambda rpm, rows: (lambda: solver),
                                 shaft_top=lambda rpm, rows, top: (shaft, fell), stack_top=lambda rpm, top: (shaft, fell))
    hot = lambda t: HotSpot(LIMIT_C + 10.0 * (t - t_lim), "c")  # noqa: E731
    monkeypatch.setattr(thermal, "peak_transient", lambda solver, start, load, d: (None, 1, hot(load)))
    def stack_steady(c, rpm, t):
        if stack_error:
            raise stack_error
        return "start"
    monkeypatch.setattr(thermal, "stack_steady", stack_steady)
    monkeypatch.setattr(thermal, "stack_peak", lambda c, rpm, t, start, d: types.SimpleNamespace(hot=hot(t)))
    return ctx, bctx


def _boost(monkeypatch, start_nm=1.0, **kw):
    ctx, bctx = _stubs(monkeypatch, **kw)
    notes: list = []
    n, r = _rate_boost(ctx, bctx, 1000.0, 12.0, start_nm, 2.0, 2.0, notes)
    return n, r, notes


@pytest.mark.parametrize("top_current, binding", [(100.0, "current"), (99.5, "current"), (80.0, "voltage")])
def test_binding_at_the_envelope_top(monkeypatch, top_current, binding):
    n, r, _ = _boost(monkeypatch, t_lim=50.0, top_current=top_current)
    assert n.binding == r.binding == binding and r.torque_nm == 10.0


def test_binding_heat(monkeypatch):
    n, r, _ = _boost(monkeypatch, t_lim=6.0)
    assert n.binding == r.binding == "heat" and 1.0 <= r.torque_nm < 10.0


def test_zero_torque_over_the_limit_gives_zero_heat(monkeypatch):
    n, r, _ = _boost(monkeypatch, start_nm=0.0, t_lim=-1.0)
    assert n.torque_nm == r.torque_nm == 0.0 and r.binding == "heat" and r.power_w == 0.0


def test_failed_start_state_gives_zero_boost_and_a_note(monkeypatch):
    n, r, notes = _boost(monkeypatch, t_lim=50.0, steady_error=ThermalRunaway("runaway"))
    assert n.torque_nm == 0.0 and n.binding == "heat" and any("start state failed" in x for x in notes)

    _, r, notes = _boost(monkeypatch, t_lim=50.0, stack_error=ThermalRunaway("runaway"))
    assert r.torque_nm == 0.0 and r.binding == "heat" and any("start state failed" in x for x in notes)


def test_no_stroke_at_the_top_is_noted_and_called_voltage(monkeypatch):
    n, r, notes = _boost(monkeypatch, t_lim=50.0, top_stroke=False)
    assert r.binding == "voltage" and any("no stroke reaches the boost EM top" in x for x in notes)
    n, r, notes = _boost(monkeypatch, t_lim=50.0, fell=True)
    assert any("no stroke reaches the boost EM top" in x for x in notes)


def _rate_context(monkeypatch, boost, with_boost, rate_boost=None):
    from srmapp.cooling import ROWS
    from srmapp.thermal import SpeedRating, rate_context

    def mk(tag):
        return SpeedRating(1000.0, 50.0, tag, 2 * tag, HotSpot(100.0, "c"), HotSpot(100.0, "c"), 90.0, 91.0, 80.0, 81.0, 1, 1)
    monkeypatch.setattr(thermal, "rate_speed", lambda *a, **k: mk(30.0) if a[1] == 5.0 else mk(10.0))
    monkeypatch.setattr(thermal, "rate_speed_stack", lambda ctx, rpm, env, start: (mk(20.0), {r: 1.0 for r in ROWS}))
    monkeypatch.setattr(thermal, "rating_speeds", lambda req, n: [1000.0])
    monkeypatch.setattr(thermal, "mechanical_loss", lambda *a, **k: types.SimpleNamespace(notes=()))
    monkeypatch.setattr(thermal, "load_material", lambda n: types.SimpleNamespace(mechanical=None, density=7600.0))
    monkeypatch.setattr(thermal, "rotor_stress", lambda *a: "STRESS")
    if rate_boost:
        monkeypatch.setattr(thermal, "_rate_boost", rate_boost)
    ctx = types.SimpleNamespace(
        req=types.SimpleNamespace(base_speed_rpm=1000.0, continuous_power_w=None, peak_duration_s=1.0, boost=boost,
                                  bus_voltage_v=400.0, max_speed_rpm=1000.0, insulation_class="H", bearing=None),
        machine=types.SimpleNamespace(materials=types.SimpleNamespace(rotor="r", stator="s")), limit=160.0,
        setup=types.SimpleNamespace(placeholder=False), envelope_at=lambda sp: {1000.0: 50.0},
        at=lambda rpm, rows: (types.SimpleNamespace(notes=(), torque_factor=1.0), types.SimpleNamespace(notes=())),
        strokes={("a", 1): 1}, check=lambda: None, solver_for=lambda rpm, rows: None, load_at=lambda rpm, rows: None,
        domain=None, shaft_top=lambda rpm, rows, top: (5.0 if rows else 7.0, False), stack_top=lambda rpm, top: (6.0, False),
        with_boost=with_boost)
    return rate_context(ctx)


def test_boost_error_never_fails_the_rating_and_normal_numbers_do_not_move(monkeypatch):
    def broken(boost, progress=None):
        raise ValueError("no thermal data at the boost voltage")
    plain = _rate_context(monkeypatch, None, None)
    bad = _rate_context(monkeypatch, BOOST, broken)
    assert bad.boost == () and bad.boost_nominal == () and any("boost not rated: no thermal data" in n for n in bad.notes)
    assert (plain.nominal, plain.rated, plain.worst) == (bad.nominal, bad.rated, bad.worst)

    bc = types.SimpleNamespace(envelope_at=lambda sp: {1000.0: 60.0}, strokes={("b", 1): 1, ("b", 2): None, ("b", 3): 1})
    rec = lambda t: thermal.BoostRating(1000.0, t, t * 104.7, "current", HotSpot(1.0, "c"), 0.0)  # noqa: E731
    good = _rate_context(monkeypatch, BOOST, lambda b, progress=None: bc,
                         rate_boost=lambda *a: (rec(7.0), rec(6.0)))
    assert (plain.nominal, plain.rated, plain.worst) == (good.nominal, good.rated, good.worst)
    assert [b.torque_nm for b in good.boost] == [6.0] and [b.torque_nm for b in good.boost_nominal] == [7.0]
    assert good.boost_n_strokes == 2 and good.n_strokes == plain.n_strokes + 2


def test_ripple_uses_the_highest_bus_voltage():
    from srmapp.turns import ripple_volts
    r = Requirements(**BASE, switching_frequency_hz=20e3, max_bus_voltage_v=450.0, boost=Boost(power_w=1.0, bus_voltage_v=440.0, duration_s=10.0))
    assert ripple_volts(r) == 450.0
    r = Requirements(**BASE, switching_frequency_hz=20e3, boost=Boost(power_w=1.0, bus_voltage_v=440.0, duration_s=10.0))
    assert ripple_volts(r) == 440.0 and ripple_volts(r.model_copy(update={"boost": None})) == 400.0


@pytest.mark.parametrize("exc", [InterruptedError("x"), MemoryError(), __import__("concurrent.futures.process", fromlist=["x"]).BrokenProcessPool("x"),
                                 __import__("srmcore.model.errors", fromlist=["x"]).WorkerCrashed([1])])
def test_boost_interrupts_and_crashes_pass_through(monkeypatch, exc):
    def broken(boost, progress=None):
        raise exc
    with pytest.raises(type(exc)):
        _rate_context(monkeypatch, BOOST, broken)


def test_boost_strokes_made_before_a_failure_are_counted(monkeypatch):
    bc = types.SimpleNamespace(envelope_at=lambda sp: {1000.0: 60.0}, strokes={("b", 1): 1, ("b", 2): 1})

    def fail(*a):
        raise ValueError("late")
    plain = _rate_context(monkeypatch, None, None)
    bad = _rate_context(monkeypatch, BOOST, lambda b, progress=None: bc, rate_boost=fail)
    assert bad.boost == () and bad.boost_n_strokes == 2 and bad.n_strokes == plain.n_strokes + 2
