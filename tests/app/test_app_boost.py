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
