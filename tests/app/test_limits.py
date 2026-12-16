import dataclasses
import math
from unittest import mock

import pytest
from conftest import make_8_6

from srmapp.limits import SEARCH_REQUIRES_PASS, frequency_limit, hard_limits, rotor_limit
from srmapp.pipeline import SearchSettings, run_search
from srmapp.requirements import Requirements
from srmapp.sizing.generator import _DIMS, _machine
from srmcore.materials.library import load_material
from srmcore.model.design import RegionMaterials
from srmcore.post.rotor_stress import rotor_stress
from srmcore.topology.imported import parametric_iron
import numpy as np

JNEX = RegionMaterials(rotor="10JNEX900")


def _req(**kw):
    values = dict(peak_power_w=1000.0, peak_torque_nm=3.2, base_speed_rpm=3000.0, max_speed_rpm=6000.0)
    values.update(kw)
    return Requirements(**values)


def test_ok_above_the_safety_factor_passes():
    lim = rotor_limit(make_8_6(materials=JNEX), _req())
    assert lim.status == "pass" and lim.value >= 1.5
    assert "7 200 r/min" in lim.note and "at least 1.5" in lim.note and "1.2 x top speed" in lim.note


def test_ok_below_the_safety_factor_fails_and_names_it():
    lim = rotor_limit(make_8_6(materials=JNEX), _req(max_speed_rpm=60000.0))
    assert lim.status == "fail" and lim.value < 1.5
    assert f"rotor safety factor {lim.value:.2f} below 1.5 at 72 000 r/min" in lim.note


def test_no_fillet_and_out_of_range_fail():
    rotor = load_material("10JNEX900")
    bare = make_8_6(materials=JNEX, rotor_fillet_radius=0.0)
    assert rotor_stress(bare, rotor.density, rotor.mechanical, 6000.0).status == "no_fillet"
    assert rotor_limit(bare, _req()).status == "fail"
    base = make_8_6(materials=JNEX)
    chord = base.rotor_outer_diameter * math.sin(base.rotor_pole_arc / 2)
    # a yoke of 0.3 x the tip chord is below the stress model's 0.55 floor
    thin = make_8_6(materials=JNEX, rotor_yoke_thickness=0.3 * chord)
    assert rotor_stress(thin, rotor.density, rotor.mechanical, 6000.0).status == "kt_out_of_range"
    assert rotor_limit(thin, _req()).status == "fail"


def test_no_strength_data_and_imported_iron_are_not_run():
    assert rotor_limit(make_8_6(), _req()).status == "not_run"
    m = make_8_6(materials=JNEX)
    imported = m.model_copy(update={"iron": parametric_iron(m)})
    assert rotor_limit(imported, _req()).status == "not_run"


def test_gate_agrees_with_the_rating_stress_at_a_temperature():
    m = make_8_6(materials=JNEX)
    rotor = load_material("10JNEX900")
    hot = rotor_stress(m, rotor.density, rotor.mechanical, 6000.0, 120.0)
    assert rotor_limit(m, _req()).value == pytest.approx(hot.safety_factor)


def test_generator_rotor_yoke_ratio_is_in_the_stress_box():
    rng = np.random.default_rng(0)
    for u in rng.random((40, _DIMS)):
        m = _machine(u, 8, 6, 4, 0.08, 0.12, 6000.0, JNEX, 1e-4)
        w_r = m.rotor_outer_diameter * np.sin(m.rotor_pole_arc / 2)
        assert 0.55 - 1e-9 <= m.rotor_yoke_thickness / w_r <= 1.0 + 1e-9


def test_search_requires_a_checked_rotor():
    assert "rotor_stress" in SEARCH_REQUIRES_PASS
    with mock.patch("srmapp.pipeline.evaluate_stage2") as ev:
        res = run_search(_req(), SearchSettings(n_candidates=8, shortlist=3, seed=1, materials=RegionMaterials()))
    assert ev.call_count == 0 and res.evaluations == ()
    assert res.limit_rejected["rotor_stress"] > 0


def test_evaluation_with_a_failing_rotor_is_infeasible():
    from test_app_evaluate import _cand, _evaluate
    from srmcore.model.design import Design, MeshSettings
    from srmapp.sizing.generator import Candidate
    bad = make_8_6(materials=JNEX, rotor_fillet_radius=0.0)
    cand = Candidate("c0", Design(machine=bad, mesh=MeshSettings(preset="screening")))
    with mock.patch("test_app_evaluate._cand", return_value=cand):
        e, _ = _evaluate(_req())
    assert e.status == "ok" and not e.feasible
    assert {l.name: l for l in e.limits}["rotor_stress"].status == "fail" and "no root fillet" in e.error


def test_frequency_limit_by_pole_set():
    def st(nr, rpm):
        return frequency_limit(nr, _req(max_speed_rpm=rpm))
    assert st(16, 10610).status == "fail" and "2829 Hz" in st(16, 10610).note
    assert st(12, 10610).status == "pass"
    assert st(12, 15915).status == "fail"
    assert st(8, 19894).status == "pass"


def test_search_drops_pole_sets_above_the_frequency_cap():
    with mock.patch("srmapp.pipeline.evaluate_stage2") as ev:
        res = run_search(_req(max_speed_rpm=60000.0), SearchSettings(n_candidates=8, shortlist=3, materials=JNEX))
    assert res.sampled == 0 and ev.call_count == 0
    assert set(res.dropped_pole_sets) == {"6/4", "8/6", "12/8", "16/12", "24/16"}
    assert "Hz" in res.dropped_pole_sets["6/4"]


def test_frequency_limit_edge_passes():
    lim = frequency_limit(12, _req(max_speed_rpm=13900.0))
    assert lim.value == 2780.0 and lim.status == "pass"


def test_search_drops_only_the_sets_above_the_cap_and_samples_the_rest():
    with mock.patch("srmapp.pipeline.evaluate_stage2"):
        res = run_search(_req(max_speed_rpm=10610.0), SearchSettings(n_candidates=10, shortlist=3, materials=JNEX))
    assert set(res.dropped_pole_sets) == {"24/16"}
    assert res.sampled == 10


def test_hard_limits_include_the_frequency_and_a_case_above_it_is_infeasible():
    assert "iron_frequency" in {lim.name for lim in hard_limits(_req(), make_8_6())}
    from test_app_evaluate import _evaluate
    e, _ = _evaluate(_req(max_speed_rpm=30000.0))
    assert not e.feasible and "Hz" in e.error


def _bending_terms(machine, span):
    from srmapp.sizing.estimates import active_mass
    e, rho, d = 205e9, 7870.0, machine.shaft_diameter     # steel_1010 library values
    ei = e * math.pi * d ** 4 / 64
    w_r = math.sqrt(48 * ei / (active_mass(machine).rotor_iron * span ** 3))
    w_s = (math.pi / span) ** 2 * math.sqrt(ei / (rho * math.pi * d ** 2 / 4))
    return w_r * 30 / math.pi, w_s * 30 / math.pi


def test_bending_speed_matches_the_hand_arithmetic_and_is_below_both_terms():
    from srmapp.mechanical import BearingSetup, first_bending_rpm
    m = make_8_6()
    r_rpm, s_rpm = _bending_terms(m, 0.3)
    expected = (1 / r_rpm ** 2 + 1 / s_rpm ** 2) ** -0.5
    got = first_bending_rpm(m, BearingSetup(span_m=0.3))
    assert got == pytest.approx(expected, rel=1e-9)
    assert got < min(r_rpm, s_rpm)


def test_longer_span_lowers_the_bending_speed():
    from srmapp.mechanical import BearingSetup, first_bending_rpm
    m = make_8_6()
    assert first_bending_rpm(m, BearingSetup(span_m=0.4)) < first_bending_rpm(m, BearingSetup(span_m=0.3))


def test_bending_limit_passes_at_6000_rpm_with_the_span_note_and_fails_when_too_fast():
    from srmapp.limits import bending_limit
    lim = bending_limit(make_8_6(), _req())
    assert lim.status == "pass" and lim.value > 1.3 * 6000
    assert "estimated" in lim.note and "double-bearing" in lim.note
    assert bending_limit(make_8_6(), _req(max_speed_rpm=40000.0)).status == "fail"
    assert "bending" in SEARCH_REQUIRES_PASS and "bending" in {x.name for x in hard_limits(_req(), make_8_6())}


def test_given_span_drops_the_span_note_but_not_the_friction_placeholder():
    from srmapp.limits import bending_limit
    from srmapp.mechanical import BearingSetup
    assert "estimated" not in bending_limit(make_8_6(), _req(bearing=BearingSetup(span_m=0.2))).note
    assert BearingSetup(span_m=0.2).placeholder
    assert not BearingSetup(count=4, span_m=0.2).placeholder


def test_bearing_limit_edges_for_each_candidate_and_lubrication():
    from srmapp.limits import bearing_limit
    from srmapp.mechanical import BearingSetup
    # No candidate: the NSK at medium preload (46 800 x 0.65 = 30 420 r/min) is the lowest set limit on grease.
    assert bearing_limit(_req(max_speed_rpm=25350.0)).status == "pass"
    nsk = bearing_limit(_req(max_speed_rpm=25360.0))
    assert nsk.status == "fail" and nsk.limit == pytest.approx(30420.0)
    assert "NSK 30BNR19HTSUMP3" in nsk.note and "preload C" in nsk.note and "medium preload" in nsk.caveat
    assert nsk.caveat.startswith("provisional")
    skf = BearingSetup(candidate="SKF 7005 CD/HCP4A")
    assert bearing_limit(_req(max_speed_rpm=29000.0, bearing=skf)).status == "pass"
    lim = bearing_limit(_req(max_speed_rpm=29050.0, bearing=skf))
    assert lim.status == "fail" and lim.limit == pytest.approx(34830.0) and lim.caveat == "" and "preload A" in lim.note
    oil = BearingSetup(candidate="SKF 7005 CD/HCP4A", lubrication="oil_air")
    assert bearing_limit(_req(max_speed_rpm=45000.0, bearing=oil)).limit == pytest.approx(54270.0)
    # No candidate on oil-air: the SKF 7006 is lowest (56 000 x 0.81 = 45 360 r/min; the NSK 72 800 x 0.65 = 47 320).
    oil_any = bearing_limit(_req(max_speed_rpm=6000.0, bearing=BearingSetup(lubrication="oil_air")))
    assert oil_any.limit == pytest.approx(45360.0) and "SKF 7006" in oil_any.note and oil_any.caveat == ""
    assert bearing_limit(_req(max_speed_rpm=6000.0)).status == "pass"
    assert "bearing_speed" in {x.name for x in hard_limits(_req(), make_8_6())}
    assert "bearing_speed" not in SEARCH_REQUIRES_PASS


def test_bike_ratio_15_top_speed_passes_the_skf_sets_and_provisionally_with_no_bearing():
    """Wheel 1326 r/min x ratio 15 = 19 890 r/min top speed; 1.2 x that is 23 868 r/min."""
    from srmapp.limits import bearing_limit
    from srmapp.mechanical import BearingSetup
    top = 1326.0 * 15
    any_set = bearing_limit(_req(max_speed_rpm=top))
    assert any_set.status == "pass" and any_set.caveat.startswith("provisional")   # rests on the unverified NSK derating
    for name in ("SKF 7005 CD/HCP4A", "SKF 7006 CD/HCP4A"):
        assert bearing_limit(_req(max_speed_rpm=top, bearing=BearingSetup(candidate=name))).status == "pass"
    assert bearing_limit(_req(max_speed_rpm=1326.0 * 12)).status == "pass"


def test_preload_factors_follow_skf_table_39():
    from srmapp.mechanical import CANDIDATE_PRELOAD, DB_PRELOAD_A, PRELOAD_SPEED_FACTOR, BEARING_SPEED_RPM
    assert PRELOAD_SPEED_FACTOR == {"A": 0.81, "B": 0.75, "C": 0.65, "D": 0.40} and DB_PRELOAD_A == 0.81
    assert set(CANDIDATE_PRELOAD) == set(BEARING_SPEED_RPM)
    assert CANDIDATE_PRELOAD["NSK 30BNR19HTSUMP3"] == "C"


def test_candidate_and_lubrication_leave_the_friction_placeholder_alone():
    from srmapp.mechanical import BearingSetup
    assert BearingSetup(candidate="SKF 7006 CD/HCP4A", lubrication="oil_air").placeholder


def test_search_above_the_bearing_speed_rejects_every_stage1_pass(monkeypatch):
    import srmapp.pipeline as pipeline
    calls = []

    def counting(req, machine):
        calls.append(machine)
        return hard_limits(req, machine)
    monkeypatch.setattr(pipeline, "hard_limits", counting)
    with mock.patch("srmapp.pipeline.evaluate_stage2") as ev:
        res = run_search(_req(max_speed_rpm=26000.0),
                         SearchSettings(n_candidates=8, shortlist=3, seed=1, materials=JNEX))
    assert ev.call_count == 0 and res.evaluations == ()
    assert calls and res.limit_rejected["bearing_speed"] == len(calls)


def _gap_rating(cases, rotor_c=100.0, bore_c=80.0):
    from srmapp.thermal import Rating, SpeedRating
    sr = SpeedRating(3000.0, 1.0, 1.0, 1.0, None, None, rotor_c, rotor_c, bore_c, bore_c, 3, 10)
    return Rating((), (sr,), (), 180.0, "H", None, None, cases, 1.1, 5, (), "0")


def _gc(closure, centrifugal):
    from srmcore.post.rotor_stress import GapClosure
    return GapClosure(centrifugal, None, None, closure, "")


def test_gap_limit_full_closure_pass_and_fail():
    from srmapp.limits import GAP_SHARE, gap_limit
    m = make_8_6()
    half = GAP_SHARE * m.air_gap
    ok = {"continuous_overspeed": _gc(0.9 * half, 0.0), "peak_overspeed": _gc(0.5 * half, 0.0)}
    assert gap_limit(m, _gap_rating(ok)).status == "pass"
    bad = {"continuous_overspeed": _gc(0.5 * half, 0.0), "peak_overspeed": _gc(1.1 * half, 0.0)}
    lim = gap_limit(m, _gap_rating(bad))
    assert lim.status == "fail" and lim.value == pytest.approx(1.1 * half)


def test_gap_limit_runs_with_assumed_expansion():
    from srmapp.limits import GAP_SHARE, gap_limit
    m = make_8_6(materials=RegionMaterials(stator="10JNEX900", rotor="10JNEX900"))
    half = GAP_SHARE * m.air_gap
    ok = {"continuous_overspeed": _gc(0.9 * half, 0.0), "peak_overspeed": _gc(0.5 * half, 0.0)}
    lim = gap_limit(m, _gap_rating(ok))
    assert lim.status in ("pass", "fail") and "not measured" in lim.caveat
    assert "not measured" not in gap_limit(make_8_6(), _gap_rating(ok)).caveat   # default materials carry no grade C expansion


def test_gap_limit_not_run_for_mixed_materials():
    from srmapp.limits import gap_limit
    m = make_8_6(materials=RegionMaterials(stator="M19", rotor="10JNEX900"))
    half = 0.5 * m.air_gap
    cases = {"continuous_overspeed": _gc(None, 0.5 * half), "peak_overspeed": _gc(None, 0.5 * half)}
    assert gap_limit(m, _gap_rating(cases, rotor_c=70.0)).status == "not_run"


def test_gap_limit_centrifugal_only_and_not_run():
    from srmapp.limits import gap_limit
    m = make_8_6(materials=RegionMaterials(stator="10JNEX900", rotor="10JNEX900"))
    half = 0.5 * m.air_gap
    cases = lambda c: {"continuous_overspeed": _gc(None, c), "peak_overspeed": _gc(None, c)}  # noqa: E731
    assert gap_limit(m, _gap_rating(cases(0.5 * half), rotor_c=70.0)).status == "pass"
    assert gap_limit(m, _gap_rating(cases(1.5 * half), rotor_c=80.0)).status == "fail"
    assert "not hotter" in gap_limit(m, _gap_rating(cases(0.5 * half), rotor_c=70.0)).note
    assert gap_limit(m, _gap_rating(cases(0.5 * half))).status == "not_run"     # rotor hotter than the bore
    other = make_8_6(materials=RegionMaterials(stator="M19", rotor="10JNEX900"))
    assert gap_limit(other, _gap_rating(cases(0.5 * half), rotor_c=70.0)).status == "not_run"
    assert gap_limit(m, None).note.endswith("no rating")
    # The rotor is cooler than the bore at the top speed but hotter at a lower speed: not run.
    from srmapp.thermal import SpeedRating
    hot = SpeedRating(1000.0, 1.0, 1.0, 1.0, None, None, 90.0, 90.0, 80.0, 80.0, 3, 10)
    cool = _gap_rating(cases(0.5 * half), rotor_c=70.0)
    mixed = dataclasses.replace(cool, rated=(hot, *cool.rated))
    assert gap_limit(m, mixed).status == "not_run"
    assert gap_limit(m, _gap_rating({})).status == "not_run"


def test_gap_limit_never_passes_with_a_speed_left_out():
    # A lower speed without a steady state and a top speed that passes: the check reports incomplete coverage.
    from srmapp.limits import GAP_SHARE, gap_limit
    from srmapp.thermal import SpeedRating
    nan = float("nan")
    m = make_8_6()
    half = GAP_SHARE * m.air_gap
    gone = SpeedRating(1000.0, 1.0, 1.0, 1.0, None, None, nan, nan, nan, nan, 3, 10)
    ok = {"continuous_overspeed": _gc(0.9 * half, 0.0), "peak_overspeed": _gc(0.5 * half, 0.0)}
    top = _gap_rating(ok)
    assert gap_limit(m, top).status == "pass"
    lim = gap_limit(m, dataclasses.replace(top, rated=(gone, *top.rated)))
    assert lim.status == "not_run" and lim.value == pytest.approx(0.9 * half)
    assert "incomplete" in lim.note and "1000 r/min" in lim.note
    # Only the peak temperature missing counts too.
    peak_gone = SpeedRating(1000.0, 1.0, 1.0, 1.0, None, None, 90.0, nan, 80.0, nan, 3, 10)
    assert gap_limit(m, dataclasses.replace(top, rated=(peak_gone, *top.rated))).status == "not_run"
    # A known closure already above the limit still fails.
    bad = _gap_rating({"continuous_overspeed": _gc(1.1 * half, 0.0), "peak_overspeed": _gc(0.5 * half, 0.0)})
    lim = gap_limit(m, dataclasses.replace(bad, rated=(gone, *bad.rated)))
    assert lim.status == "fail" and lim.value == pytest.approx(1.1 * half) and "1000 r/min" in lim.note
    # The worst set is used when present.
    assert gap_limit(m, dataclasses.replace(top, worst=(gone, *top.rated))).status == "not_run"
    # Centrifugal-only path: the known speeds have the rotor cooler than the bore, one speed is missing.
    j = make_8_6(materials=RegionMaterials(stator="10JNEX900", rotor="10JNEX900"))
    jhalf = 0.5 * j.air_gap
    cool = _gap_rating({"continuous_overspeed": _gc(None, 0.5 * jhalf), "peak_overspeed": _gc(None, 0.5 * jhalf)},
                       rotor_c=70.0)
    assert gap_limit(j, cool).status == "pass"
    lim = gap_limit(j, dataclasses.replace(cool, rated=(gone, *cool.rated)))
    assert lim.status == "not_run" and "incomplete" in lim.note


def test_nsk_and_estimated_span_caveats_are_set_on_a_passing_design():
    from srmapp.limits import bearing_limit, bending_limit
    m = make_8_6(materials=JNEX)
    b = bearing_limit(_req(max_speed_rpm=6000.0))
    assert b.status == "pass" and "top speed at most 25 350 r/min" in b.caveat and "31 590 r/min" in b.caveat
    g = bending_limit(m, _req(max_speed_rpm=3000.0))
    assert g.status == "pass" and "bearing span is estimated" in g.caveat


def test_span_shorter_than_the_active_length_fails_bending():
    from srmapp.limits import bending_limit
    from srmapp.mechanical import BearingSetup
    m = make_8_6(materials=JNEX)
    lim = bending_limit(m, _req(max_speed_rpm=3000.0, bearing=BearingSetup(span_m=0.01)))
    assert lim.status == "fail" and "shorter than" in lim.note and lim.caveat == ""


def test_gap_cases_take_the_speed_that_closes_the_gap_most():
    from srmapp.thermal import SpeedRating, gap_cases
    m = make_8_6(materials=RegionMaterials(stator="10JNEX900", rotor="10JNEX900"))
    mat = load_material("10JNEX900")
    hot = SpeedRating(1000.0, 1.0, 1.0, 1.0, None, None, 150.0, 160.0, 80.0, 85.0, 3, 10)    # rotor far above the bore
    top = SpeedRating(6000.0, 1.0, 1.0, 1.0, None, None, 90.0, 95.0, 85.0, 90.0, 3, 10)
    both = gap_cases(m, mat, mat, 6000.0, [hot, top])
    only_top = gap_cases(m, mat, mat, 6000.0, [top])
    only_hot = gap_cases(m, mat, mat, 6000.0, [hot])
    for key in ("continuous_max", "continuous_overspeed", "peak_max", "peak_overspeed"):
        assert both[key].closure == pytest.approx(only_hot[key].closure)
        assert both[key].closure > only_top[key].closure
        assert both[key].centrifugal == pytest.approx(only_top[key].centrifugal)
    assert both["peak_overspeed"].centrifugal > both["peak_max"].centrifugal


def test_gap_closure_fails_on_a_lower_speed_when_the_top_speed_has_no_temperature(monkeypatch):
    import types

    from srmapp import thermal
    from srmapp.cooling import ROWS
    from srmapp.limits import GAP_SHARE, gap_limit
    from srmapp.thermal import HotSpot, SpeedRating, rate_context

    m = make_8_6(materials=RegionMaterials(stator="10JNEX900", rotor="10JNEX900"))
    low, top, nan = 1000.0, 2000.0, float("nan")
    # rotor growth alone three times the allowed closure, bore at the reference temperature
    rotor_c = 20.0 + 3 * GAP_SHARE * m.air_gap / (12e-6 * m.rotor_outer_radius)

    def mk(rpm, rotor, bore):
        return SpeedRating(rpm, 5.0, 1.0, 2.0, HotSpot(100.0, "c"), HotSpot(100.0, "c"), rotor, rotor, bore, bore, 1, 1)
    sets = {low: mk(low, rotor_c, 20.0), top: mk(top, nan, nan)}
    monkeypatch.setattr(thermal, "rate_speed", lambda rpm, *a, **k: sets[rpm])
    monkeypatch.setattr(thermal, "rate_speed_stack", lambda ctx, rpm, env, start: (sets[rpm], {r: 1.0 for r in ROWS}))
    monkeypatch.setattr(thermal, "rating_speeds", lambda req, n: [low, top])
    monkeypatch.setattr(thermal, "mechanical_loss", lambda *a, **k: types.SimpleNamespace(notes=()))
    monkeypatch.setattr(thermal, "rotor_stress", lambda *a: None)
    ctx = types.SimpleNamespace(
        req=types.SimpleNamespace(base_speed_rpm=low, continuous_power_w=None, peak_duration_s=1.0, boost=None,
                                  bus_voltage_v=400.0, max_speed_rpm=top, insulation_class="H", bearing=None),
        machine=m, limit=180.0, setup=types.SimpleNamespace(placeholder=False),
        envelope_at=lambda sp: {s: 50.0 for s in sp},
        at=lambda rpm, rows: (types.SimpleNamespace(notes=(), torque_factor=1.0), types.SimpleNamespace(notes=())),
        strokes={}, check=lambda: None, solver_for=lambda rpm, rows: None, load_at=lambda rpm, rows: None,
        domain=None, shaft_top=lambda rpm, rows, t: (t, False), stack_top=lambda rpm, t: (t, False))
    rating = rate_context(ctx)
    assert rating.gap and any("2000 r/min" in n for n in rating.notes)
    lim = gap_limit(m, rating)
    assert lim.status == "fail" and lim.value > GAP_SHARE * m.air_gap and "2000" in lim.note


def test_bending_stack_top_keeps_a_passing_top():
    from srmapp.limits import bending_stack_top
    assert bending_stack_top(make_8_6(), _req(), 0.192) == 0.192


def test_bending_stack_top_is_the_longest_passing_stack():
    from srmapp.limits import BENDING_STACK_TOL, bending_limit, bending_stack_top
    m, req, top = make_8_6(), _req(max_speed_rpm=20000.0), 0.192
    assert bending_limit(m.model_copy(update={"stack_length": top}), req).status == "fail"
    s = bending_stack_top(m, req, top)
    assert 0 < s < top
    assert bending_limit(m.model_copy(update={"stack_length": s}), req).status == "pass"
    assert bending_limit(m.model_copy(update={"stack_length": s + 2 * BENDING_STACK_TOL * top}), req).status == "fail"
    # a faster machine needs a shorter stack
    assert bending_stack_top(m, _req(max_speed_rpm=40000.0), top) < s


def test_bending_stack_top_is_zero_when_no_stack_passes():
    from srmapp.limits import bending_stack_top
    from srmapp.mechanical import BearingSetup
    assert bending_stack_top(make_8_6(), _req(bearing=BearingSetup(span_m=0.01)), 0.192) == 0.0
