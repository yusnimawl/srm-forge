import math

import pytest

from conftest import make_8_6, make_12_8, make_24_16
from srmcore.model.errors import InputError
from srmcore.topology.primitives import sample_segment
from srmcore.topology.radial import _coil_sides, build_outline


@pytest.mark.parametrize("make", [make_8_6, make_12_8, make_24_16])
def test_phases_follow_the_counter_clockwise_motoring_order(make):
    """At rotor angle 0 pole 0 (phase A) is aligned. The phase whose pole leads the rotor pole by the
    smallest positive angle pulls counter-clockwise next, so letters must advance B, C, D in that order."""
    p = make()
    tau_s, tau_r = 2 * math.pi / p.n_stator_poles, 2 * math.pi / p.n_rotor_poles
    phase_of_pole = {s.pole: s.phase for s in _coil_sides(p)}
    lead = {k: (k * tau_s) % tau_r for k in range(p.n_phases)}
    order = sorted(range(p.n_phases), key=lambda k: lead[k] if k else tau_r)   # pole 0 (A) counts as last
    assert [phase_of_pole[k] for k in order] == list(range(1, p.n_phases)) + [0]


def _pts(coil):
    return [q for s in coil.boundary for q in sample_segment(s, 1e-4)]


def test_coil_count_names_and_signs(srm_8_6):
    coils = build_outline(srm_8_6).coil_sides
    assert len(coils) == 16
    assert len({c.name for c in coils}) == 16
    by_name = {c.name: c for c in coils}
    upper0 = [c for c in coils if c.pole == 0 and c.sign == +1][0]
    assert upper0.name == "coil_A1+"
    assert by_name["coil_A2-"].pole == 4 and by_name["coil_A2+"].pole == 4
    assert {c.phase for c in coils} == {0, 1, 2, 3}


def test_coil_boundaries_closed(reference_design):
    for c in build_outline(reference_design).coil_sides:
        segs = list(c.boundary)
        assert len(segs) == 4
        assert all(math.dist(a.end, b.start) < 1e-12 for a, b in zip(segs, segs[1:] + segs[:1]))


def test_coil_stays_inside_its_half_slot(srm_8_6):
    p = srm_8_6
    o = build_outline(p)
    upper0 = [c for c in o.coil_sides if c.pole == 0 and c.sign == +1][0]
    r_in = p.bore_radius + p.coil_inner_clearance
    r_out = p.stator_yoke_inner_radius - 2 * p.stator_fillet_radius - p.slot_liner_thickness
    half = p.stator_pole_arc / 2
    face_end = (p.bore_radius * math.cos(half), p.bore_radius * math.sin(half))
    tau = p.stator_pole_taper
    n = (-math.sin(tau), math.cos(tau))
    clearances = []
    for x, y in _pts(upper0):
        assert r_in - 1e-12 <= math.hypot(x, y) <= r_out + 1e-12
        assert math.atan2(y, x) < math.pi / p.n_stator_poles
        clearance = (x - face_end[0]) * n[0] + (y - face_end[1]) * n[1]
        assert clearance >= p.slot_liner_thickness - 1e-12
        clearances.append(clearance)
    assert min(clearances) == pytest.approx(p.slot_liner_thickness, rel=1e-6)


def test_coils_sharing_a_slot_are_one_liner_apart(srm_8_6):
    o = build_outline(srm_8_6)
    a = [c for c in o.coil_sides if c.pole == 0 and c.sign == +1][0]   # upper side of pole 0
    b = [c for c in o.coil_sides if c.pole == 1 and c.sign == -1][0]   # lower side of pole 1
    gap = min(math.dist(p, q) for p in _pts(a) for q in _pts(b))
    assert gap == pytest.approx(srm_8_6.slot_liner_thickness, rel=0.05)


def test_clearance_too_large_is_input_error():
    with pytest.raises(InputError) as info:
        build_outline(make_8_6(coil_inner_clearance=0.03))
    assert any(i.parameter == "coil_inner_clearance" and i.rule == "coil_fit" for i in info.value.issues)


def test_liner_too_thick_is_input_error():
    with pytest.raises(InputError) as info:
        build_outline(make_8_6(slot_liner_thickness=0.01))
    assert any(i.parameter == "slot_liner_thickness" and i.rule == "coil_fit" for i in info.value.issues)


def _pole_polarity(p):
    """N/S per stator pole, from the sign of each pole's first (upper) coil side."""
    first = {}
    for s in _coil_sides(p):
        first.setdefault(s.pole, s.sign)
    return "".join("N" if first[k] > 0 else "S" for k in sorted(first))


@pytest.mark.parametrize("make, grouped, alternating", [
    (make_8_6, "NNNNSSSS", "NSNSSNSN"),
    (make_12_8, "NNNSSSNNNSSS", "NSNSNSNSNSNS"),
])
def test_coil_polarity_patterns(make, grouped, alternating):
    p = make()
    assert p.coil_polarity == "grouped" and _pole_polarity(p) == grouped
    assert _pole_polarity(p.model_copy(update={"coil_polarity": "alternating"})) == alternating


@pytest.mark.parametrize("make", [make_8_6, make_12_8, make_24_16])
def test_every_phase_alternates_its_own_poles_under_both_polarities(make):
    for pol in ("grouped", "alternating"):
        p = make().model_copy(update={"coil_polarity": pol})
        poles = {s.phase: [] for s in _coil_sides(p)}
        for s in _coil_sides(p):
            if s.pole not in poles[s.phase]:
                poles[s.phase].append(s.pole)
        first = {}
        for s in _coil_sides(p):
            first.setdefault(s.pole, s.sign)
        for phase, ks in poles.items():
            seq = [first[k] for k in sorted(ks)]
            assert all(a == -b for a, b in zip(seq, seq[1:])), (pol, phase, seq)


def test_grouped_polarity_is_left_out_of_the_json_so_hashes_stay():
    p = make_8_6()
    assert "coil_polarity" not in p.model_dump_json()
    alt = p.model_copy(update={"coil_polarity": "alternating"})
    assert '"coil_polarity":"alternating"' in alt.model_dump_json()
    assert type(p).model_validate_json(alt.model_dump_json()).coil_polarity == "alternating"
