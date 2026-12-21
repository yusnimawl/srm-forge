"""Independent checks for the offline lamination search."""
import math

import numpy as np
import pytest

from examples.shape_lab.geometry import Shape, baseline, section
from srmapp.sizing.estimates import active_mass
from srmcore.model.validator import validate_params
from srmcore.topology.dxf_io import import_dxf, write_dxf
from srmcore.topology.imported import check_iron, iron_areas


def test_zero_change_preserves_machine_and_mass():
    original = baseline()
    m = section(original, Shape())
    assert m.iron and not m.iron.stator_holes and not m.iron.rotor_holes
    assert active_mass(m).total == pytest.approx(9.04085787)
    assert m.model_copy(update={"iron": None}) == original


def test_curved_stator_and_rotor_with_pockets_round_trip():
    original = baseline()
    m = section(original, Shape(stator_inset=1.8, rotor_inset=1.5, stator_window=2, rotor_window=1.5))
    assert len(m.iron.stator_holes) == 8 and len(m.iron.rotor_holes) == 6
    assert len(m.iron.stator_bore) > 8*4
    assert len(m.iron.rotor_outer) > 6*6
    assert active_mass(m).total < active_mass(original).total
    assert m.air_gap == original.air_gap
    assert not [i for i in check_iron(m) + validate_params(m) if i.severity == "error"]
    imported, issues = import_dxf(write_dxf(m), original)
    assert imported is not None, issues
    assert iron_areas(imported) == pytest.approx(iron_areas(m.iron), rel=1e-5)


def test_relaxed_dimensions_do_not_turn_off_starting_or_web_checks():
    original = baseline()
    assert section(original, Shape(od_mm=222)).stator_outer_diameter == pytest.approx(.222)
    with pytest.raises(ValueError, match="self_starting"):
        section(original, Shape(rotor_arc_deg=14))
    with pytest.raises(ValueError):
        section(original, Shape(rotor_window=12))


def test_rotating_annulus_peak_and_speed_scaling():
    from srmcore.solvers.elastic import elastic_fe_mesh
    a, b, nr, nt = 0.02, 0.05, 14, 90
    nodes = np.array([(r*math.cos(t), r*math.sin(t)) for r in np.linspace(a, b, nr+1)
                      for t in np.arange(nt)*2*math.pi/nt])
    tris = []
    for i in range(nr):
        for j in range(nt):
            x, y = i*nt+j, i*nt+(j+1)%nt
            tris.extend([(x, y, x+nt), (y, y+nt, x+nt)])
    def stress(omega):
        return elastic_fe_mesh(nodes, np.asarray(tris), 7490., 2e11, .33, omega, a, b)
    result = stress(1000)
    expected = 7490 * 1000**2 / 4 * (3.33*b*b + .67*a*a)
    assert result.peak == pytest.approx(expected, rel=.025)
    assert stress(500).peak == pytest.approx(result.peak/4)


def test_stack_scaling_keeps_end_turns_and_rejects_stress():
    from examples.shape_lab.screen import options, mark_front
    m = section(baseline(), Shape())
    em = dict(torque_nm=30., iron_w=500., stress_factor=2., ripple=.5, saliency=4.,
              rms_a=[80.]*4, flux_wb=.18, peak_a=130.)
    rows = options(m, em, [75, 150], 20)
    a, b = rows
    assert b["torque_nm"] == pytest.approx(a["torque_nm"]*2)
    assert b["iron_w"] == pytest.approx(a["iron_w"]*2)
    assert a["dc_w"] < b["dc_w"] < 2*a["dc_w"]
    assert a["mass_kg"] < b["mass_kg"] < 2*a["mass_kg"]
    assert a["j_rms"] == b["j_rms"]
    dominated = dict(a, dc_w=a["dc_w"]*2, mass_kg=2*a["mass_kg"])
    unsafe = options(m, em | {"stress_factor":.8}, [65], 20)[0]
    mark_front([a,b,dominated,unsafe])
    assert a["front"] and b["front"]
    assert not dominated["front"] and not unsafe["front"] and unsafe["excluded"]


def test_waveform_is_four_phase_and_cyclic():
    from examples.shape_lab.screen import excitation
    angles, currents = excitation(24)
    assert len(angles) == 24 and currents.shape == (24,4)
    assert currents.max() == pytest.approx(133.28)
    assert not np.allclose(currents[:,0], np.roll(currents[:,1], -6))


def test_wide_stator_arcs_survive_rounding():
    from examples.shape_lab.study import SEEDS
    m = section(baseline(), dict(SEEDS)["Wide stator"])
    for seg in m.iron.rotor_outer:
        if seg.kind == "arc":
            assert abs(math.dist(seg.start,seg.center)-math.dist(seg.end,seg.center)) < 1e-7


def test_rotor_can_gain_iron_without_cutting_the_stator_or_moving_the_tip():
    old = baseline()
    m = section(old, Shape(rotor_inset=-1.1))
    assert active_mass(m).rotor_iron > active_mass(old).rotor_iron
    assert active_mass(m).stator_iron == pytest.approx(active_mass(old).stator_iron)
    assert m.rotor_outer_radius == old.rotor_outer_radius


def test_nsga_keeps_nondominated_extremes_and_ignores_constant_columns():
    from examples.shape_lab.evolution import rank_and_distance
    rank, crowd = rank_and_distance([[1,5,3],[3,3,3],[5,1,3],[4,4,3],[6,6,3]])
    assert rank.tolist() == [0,0,0,1,2]
    assert np.isinf(crowd[[0,2]]).all()
    assert crowd[1] == pytest.approx(2)
    with pytest.raises(ValueError):
        rank_and_distance([[1,float('nan')]])


def test_breeding_is_reproducible_and_mutates_pocket_topology():
    from examples.shape_lab.evolution import breed
    original = Shape(180,93,22,16)
    def offspring():
        rng = np.random.default_rng(17)
        return [breed(original,original,rng,(160,240)) for _ in range(50)]
    trial = offspring()
    assert trial == offspring()
    assert len(set(trial)) > 10
    assert any(c.rotor_inset < 0 for c in trial)
    assert any(c.stator_window > 0 for c in trial)
    assert all(160 <= c.od_mm <= 240 and c.rotor_arc_deg >= 15 for c in trial)


def test_equal_torque_selection_recalculates_mass_and_loss():
    from examples.shape_lab.evolution import match
    from examples.shape_lab.screen import options
    m = baseline()
    em = dict(torque_nm=30., iron_w=500., stress_factor=2., ripple=.5, saliency=4.,
              rms_a=[80.]*4, flux_wb=.18, peak_a=130.)
    matched = match(m,em,25.,[55.,150.],20.)
    assert matched["torque_nm"] == pytest.approx(25.)
    assert matched["mass_kg"] == pytest.approx(options(m,em,[m.stack_length*1000*25/30],20)[0]["mass_kg"])
    assert match(m,em,25.,[90.,150.],20.) is None
    assert match(m,em | {"stress_factor":.8},25.,[55.,150.],20.) is None


def test_refinement_keeps_the_coarse_data_and_uses_a_new_reference(tmp_path, monkeypatch):
    from examples.shape_lab import refine
    from examples.shape_lab.study import prepare, SEEDS

    path = tmp_path / "report.json"
    report = prepare(path, 24, [SEEDS[0], SEEDS[-1]])
    report.update(state="finished", stacks=[55,190], rms_cap=20)
    for s in report["sections"]:
        s.update(status="solved", torque_nm=31., notes=["range"], divisions=1008)
    torques = iter([30.,25.])
    def evaluate(*args):
        return dict(torque_nm=next(torques), iron_w=500., stress_factor=2., ripple=.5, saliency=4.,
                    rms_a=[80.]*4, flux_wb=.18, peak_a=130., divisions=1008)
    monkeypatch.setattr(refine, "evaluate", evaluate)
    checks = refine.check(report, path, [1], 56, 1)
    assert [s["torque_nm"] for s in checks] == [30.,25.]
    assert checks[1]["matched"]["torque_nm"] == pytest.approx(30.)
    assert report["sections"][1]["torque_nm"] == 31.
    assert report["sections"][1]["notes"] == ["range"]


def test_bad_check_cannot_be_attached_to_another_shape(tmp_path):
    from examples.shape_lab.refine import annotate
    s = dict(key="section-00", name="Test", notes=["range"], ripple=.4)
    with pytest.raises(ValueError):
        annotate([s], [dict(key="section-00",name="Other",samples=56,ripple=.3)])
    annotate([s], [dict(key="section-00",name="Test",samples=56,ripple=.3)])
    assert s["notes"][0] == "range"
    assert "30.0%" in s["notes"][-1]
    assert s["ripple"] == .4
