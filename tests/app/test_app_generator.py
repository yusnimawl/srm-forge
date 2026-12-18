import pytest

from srmapp.requirements import Requirements
from srmapp.sizing.generator import POLE_SETS, REFERENCE_TURNS, sample_candidates
from srmcore.model.design import RegionMaterials
from srmcore.model.validator import require_valid
from srmcore.topology.radial import build_outline


def _req(**kw):
    values = dict(peak_power_w=30_000.0, peak_torque_nm=95.5, base_speed_rpm=3000.0, max_speed_rpm=9000.0)
    values.update(kw)
    return Requirements(**values)


def test_deterministic_for_a_seed():
    a, _ = sample_candidates(_req(), 8, seed=3)
    b, _ = sample_candidates(_req(), 8, seed=3)
    assert [c.id for c in a] == [c.id for c in b]
    c, _ = sample_candidates(_req(), 8, seed=4)
    assert [x.id for x in a] != [x.id for x in c]


def test_every_candidate_is_valid_and_fits():
    cands, dropped = sample_candidates(_req(), 12, seed=1)
    assert len(cands) > 0
    assert set(dropped) == {"validator", "fit", "length"}
    for c in cands:
        require_valid(c.design)
        build_outline(c.design.machine)


def test_all_pole_sets_are_represented():
    cands, _ = sample_candidates(_req(), 16, seed=0)
    seen = {(c.design.machine.n_stator_poles, c.design.machine.n_rotor_poles) for c in cands}
    assert seen == {(s, r) for s, r, _ in POLE_SETS}


def test_outer_diameter_limit_is_respected():
    cands, _ = sample_candidates(_req(max_outer_diameter_m=0.15), 8, seed=0)
    assert all(c.design.machine.stator_outer_diameter <= 0.15 for c in cands)


def test_full_preset_reference_turns_and_speed_are_set():
    cands, _ = sample_candidates(_req(), 8, seed=0)
    assert all(c.design.mesh.preset == "full" for c in cands)
    assert all(c.design.machine.turns_per_pole == REFERENCE_TURNS for c in cands)
    assert cands[0].design.machine.max_speed_rpm == 9000.0


def test_ids_are_unique():
    cands, _ = sample_candidates(_req(), 16, seed=0)
    assert len({c.id for c in cands}) == len(cands)


def test_very_restrictive_limit_returns_nothing_and_counts_drops():
    cands, dropped = sample_candidates(_req(max_outer_diameter_m=0.011), 8, seed=0)
    assert cands == []
    assert sum(dropped.values()) > 0


def test_split_is_even_over_pole_sets():
    cands, _ = sample_candidates(_req(), 8, seed=0)
    counts = [sum(c.design.machine.n_stator_poles == s for c in cands) for s, _, _ in POLE_SETS]
    assert counts == [2, 2, 2, 1, 1]


def test_small_n_uses_first_pole_sets():
    cands, _ = sample_candidates(_req(), 3, seed=0)
    assert [c.design.machine.n_stator_poles for c in cands] == [s for s, _, _ in POLE_SETS[:3]]


def test_materials_and_their_lamination_thickness_are_set():
    mats = RegionMaterials(stator="10JNEX900", rotor="10JNEX900")
    cands, _ = sample_candidates(_req(), 8, seed=0, materials=mats)
    assert all(c.design.machine.materials == mats for c in cands)
    assert all(c.design.machine.lamination_thickness == 1e-4 for c in cands)


def test_sample_candidates_preset():
    kept, _ = sample_candidates(_req(), 4, seed=0, preset="screening")
    assert kept and all(c.design.mesh.preset == "screening" for c in kept)


def test_16_12_samples_pass_the_validator_and_the_fit_check():
    cands, _ = sample_candidates(_req(), 4, seed=0, pole_sets=[(16, 12, 4)])
    assert len(cands) == 4 and all(c.design.machine.n_rotor_poles == 12 for c in cands)


def test_unset_length_limit_keeps_the_old_stack_mapping():
    import numpy as np
    from conftest import make_8_6
    from srmapp.sizing.generator import _DIMS, _machine
    for u in np.random.default_rng(0).random((5, _DIMS)):
        m = _machine(u, 8, 6, 4, 0.08, 0.12, 6000.0, RegionMaterials(), 1e-4)
        assert m.stack_length == m.stator_outer_diameter * (0.25 + 0.95 * u[1])


def test_length_limit_caps_the_total_and_still_fills_n():
    from srmapp.sizing.estimates import active_length
    limit = 0.07
    cands, dropped = sample_candidates(_req(max_length_m=limit), 12, seed=0)
    assert len(cands) == 12 and dropped["length"] > 0
    assert all(active_length(c.design.machine) <= limit for c in cands)


def test_stack_solve_puts_every_stack_at_the_top():
    from srmapp.sizing.estimates import active_length
    for limit in (0.18, 0.15, 0.12, 0.10, 0.07):
        for seed in range(3):
            cands, _ = sample_candidates(_req(max_outer_diameter_m=0.2, max_length_m=limit), 12, seed=seed, stack_solve=True)
            assert cands
            for c in cands:
                m = c.design.machine
                assert active_length(m) <= limit
                assert (active_length(m) == pytest.approx(limit, abs=1e-9)
                        or m.stack_length == pytest.approx(1.2 * m.stator_outer_diameter))


def test_stack_top_never_exceeds_the_limit_and_drops_a_tiny_one():
    from conftest import make_8_6
    from srmapp.sizing.estimates import active_length
    from srmapp.sizing.generator import _stack_top
    m = make_8_6()
    for limit in (0.18, 0.15, 0.12, 0.10, 0.07):
        top = _stack_top(m, limit)
        assert active_length(m.model_copy(update={"stack_length": top})) <= limit
    assert _stack_top(m, 1e-4) <= 0


def test_stack_solve_without_length_limit_uses_1_2_od():
    cands, _ = sample_candidates(_req(max_outer_diameter_m=0.2), 6, seed=0, stack_solve=True)
    assert cands and all(c.design.machine.stack_length == pytest.approx(1.2 * c.design.machine.stator_outer_diameter)
                         for c in cands)


def test_stack_solve_keeps_the_other_seven_dimensions():
    req = _req(max_outer_diameter_m=0.2)
    a, _ = sample_candidates(req, 6, seed=3)
    b, _ = sample_candidates(req, 6, seed=3, stack_solve=True)
    assert a and len(a) == len(b)
    for x, y in zip(a, b):
        mx, my = x.design.machine, y.design.machine
        assert mx.model_copy(update={"stack_length": 0}) == my.model_copy(update={"stack_length": 0})


def test_stack_solve_under_a_tight_limit_stays_within_it():
    from srmapp.sizing.estimates import active_length
    cands, dropped = sample_candidates(_req(max_outer_diameter_m=0.2, max_length_m=0.05), 12, seed=0, stack_solve=True)
    assert all(active_length(c.design.machine) <= 0.05 + 1e-9 for c in cands)
    assert all(c.design.machine.stack_length > 0 for c in cands)


def test_stack_solve_tops_at_the_bending_limit():
    from srmapp.limits import bending_limit, bending_stack_top
    req = _req(max_outer_diameter_m=0.2, max_speed_rpm=20000.0)
    cands, _ = sample_candidates(req, 12, seed=0, stack_solve=True)
    assert cands
    cut = 0
    for c in cands:
        m = c.design.machine
        full = 1.2 * m.stator_outer_diameter
        if bending_stack_top(m, req, full) == 0.0:   # fails at every stack: kept at the top, the search rejects it
            assert m.stack_length == pytest.approx(full)
            continue
        assert bending_limit(m, req).status == "pass"
        if m.stack_length < full - 1e-9:
            cut += 1
        else:
            assert m.stack_length == pytest.approx(full) and bending_stack_top(m, req, full) == pytest.approx(full)
    assert cut > 0


def test_bending_cap_keeps_the_drop_counts_and_can_be_left_out():
    req = _req(max_outer_diameter_m=0.2, max_speed_rpm=20000.0)
    capped, drops = sample_candidates(req, 30, seed=1, stack_solve=True)
    plain, plain_drops = sample_candidates(req, 30, seed=1, stack_solve=True, bending_cap=False)
    assert drops == plain_drops and drops["fit"] > 0
    assert len(capped) == len(plain)
    assert all(a.design.machine.stack_length <= b.design.machine.stack_length + 1e-15 for a, b in zip(capped, plain))
    assert all(b.design.machine.stack_length == pytest.approx(1.2 * b.design.machine.stator_outer_diameter)
               for b in plain)


def test_alternating_polarity_is_set_on_every_candidate_and_changes_only_ids():
    grouped, _ = sample_candidates(_req(), 6, seed=2)
    alternating, _ = sample_candidates(_req(), 6, seed=2, coil_polarity="alternating")
    assert [c.design.machine.coil_polarity for c in grouped] == ["grouped"] * len(grouped)
    assert [c.design.machine.coil_polarity for c in alternating] == ["alternating"] * len(alternating)
    assert len(grouped) == len(alternating)
    for g, a in zip(grouped, alternating):
        assert g.id != a.id
        assert a.design.machine.model_copy(update={"coil_polarity": "grouped"}) == g.design.machine
