"""Magnetic-only studies: StudySpec.rate and goals, the swept lines, and the Pareto-spread finalists."""
import dataclasses
import math
from unittest import mock

import numpy as np
import pytest

from srmapp.cooling import CoolingSetup
from srmapp.drive.envelope import Envelope
from srmapp.evaluate import Evaluation
from srmapp.goals import Goals, GoalSettings
from srmapp.study import (MAGNETIC_ONLY_NOTE, OUTPUT, DesignLine, StudySpec, export_setups, pareto_finalists,
                          pick_finalists, read_lines, requirements_for, run_all, run_hash, run_keys, settings_for,
                          winners)

STUDY = StudySpec(name="t", requirements=dict(peak_power_w=630.0), speed=dict(wheel_rpm=9000.0, base_share=1 / 3, ratios=(1.0,)),
                  coolings={"jacket": CoolingSetup()}, seeds=(1,), settings=dict(n_candidates=12, shortlist=3), finalists=2)
J_CAP = 20e6
MAG = StudySpec(**{**STUDY.model_dump(), "rate": False, "goals": GoalSettings(stacks=3),
                   "settings": {**STUDY.settings, "j_limit": J_CAP}})


def hashes(spec):
    return [run_hash(requirements_for(spec, k.ratio, k.cooling), settings_for(spec, k.seed)) for k in run_keys(spec)]


def test_rate_false_takes_default_goals_and_drops_loss_proxy():
    s = StudySpec(**{**STUDY.model_dump(), "rate": False, "settings": {**STUDY.settings, "j_limit": J_CAP}})
    assert s.goals == GoalSettings()
    st = settings_for(s, 1)
    assert st.loss_only is False and st.thermal is False and st.goals == GoalSettings()
    assert st.j_limit == J_CAP
    assert settings_for(STUDY, 1).goals is None and settings_for(STUDY, 1).loss_only is True


def test_magnetic_only_needs_a_current_density_cap():
    with pytest.raises(ValueError, match="needs settings.j_limit"):
        StudySpec(**{**STUDY.model_dump(), "rate": False})


def test_j_limit_must_be_positive():
    with pytest.raises(ValueError, match="positive number"):
        StudySpec(**{**STUDY.model_dump(), "settings": {**STUDY.settings, "j_limit": 0}})


def test_run_hash_unchanged_by_default_and_changed_by_goals():
    base = hashes(STUDY)
    assert hashes(StudySpec(**STUDY.model_dump())) == base
    with_goals = STUDY.model_copy(update={"goals": GoalSettings()})
    assert hashes(with_goals) != base
    assert hashes(MAG) != base and hashes(MAG) != hashes(with_goals)
    assert "goals" not in repr(settings_for(MAG, 1))   # the goals enter the hash once, as their own part


def _recipe_hashes(spec):
    """The run hash recipe of a goals study before the single-pulse rule existed."""
    import hashlib

    import srmcore
    from srmapp import __version__
    out = []
    for k in run_keys(spec):
        st = settings_for(spec, k.seed)
        h = hashlib.sha256()
        for part in (requirements_for(spec, k.ratio, k.cooling).model_dump_json(), repr(st), __version__,
                     srmcore.__version__, f"goals={st.goals!r}"):
            h.update(part.encode())
            h.update(b"\0")
        out.append(h.hexdigest())
    return out


def test_single_pulse_off_keeps_the_run_hash_and_on_changes_it():
    off = StudySpec(**{**MAG.model_dump(), "goals": GoalSettings(stacks=3, single_pulse=False)})
    on = StudySpec(**{**MAG.model_dump(), "goals": GoalSettings(stacks=3, single_pulse=True)})
    assert repr(off.goals) == repr(MAG.goals) == "GoalSettings(stacks=3, couple='pareto', max_passes=4, n_angles=60)"
    assert hashes(off) == hashes(MAG) == _recipe_hashes(MAG)
    assert hashes(on) != hashes(MAG)
    assert settings_for(on, 1).goals.single_pulse


def test_single_pulse_needs_a_magnetic_only_study():
    with pytest.raises(ValueError, match="single_pulse needs a magnetic-only study"):
        StudySpec(**{**STUDY.model_dump(), "goals": GoalSettings(single_pulse=True)})
    StudySpec(**{**STUDY.model_dump(), "goals": GoalSettings()})          # a rated study with goals stays allowed
    s = StudySpec(**{**MAG.model_dump(), "goals": {"single_pulse": True}})
    assert s.goals == GoalSettings(single_pulse=True) and not s.rate


def test_design_line_carries_the_phase_overlap_and_the_single_pulse_rule():
    from srmapp.study import goal_fields
    assert goal_fields(None)["phases_on_base"] is None and goal_fields(None)["single_pulse"] is None
    g = dataclasses.replace(_goals("c", 0, 0.05, 1.0), phases_on_base=1.25, phases_on_top=2.0, single_pulse=True)
    f = goal_fields(g)
    assert (f["phases_on_base"], f["phases_on_top"], f["single_pulse"]) == (1.25, 2.0, True)
    assert goal_fields(dataclasses.replace(g, phases_on_top=math.nan))["phases_on_top"] is None


def _goals(cid, k, stack, mass):
    return Goals(cid, k, stack, torque_base_nm=1.0 + k, power_top_w=700.0 + k, ripple_base=0.5, ripple_top=0.4,
                 ripple=0.5 - 0.1 * k, ripple_uncoupled=0.4, coupling_rel_base=-0.02, coupling_rel_top=-0.01,
                 coupling_from="own", meets=True)


@pytest.fixture
def fake_sweep():
    def stage2(candidate, req, stage, **kw):
        assert kw["goals"] == GoalSettings(stacks=3) and kw["loss_only"] is False
        kw["progress"](1, 4)
        env = Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3))
        evs = []
        for k in range(3):
            e = Evaluation(f"{candidate.id}-s{k}", candidate.design, "ok", "", stage.mass.total * (1 + k), None,
                           1.2, 1.1, 5500.0, 5.5, 0.9, True, env, None, em_peak_kw_per_kg=5.5,
                           goals=_goals(candidate.id, k, 0.05 + 0.01 * k, stage.mass.total))
            evs.append(e)
        return dataclasses.replace(evs[0], sweep=tuple(evs[1:]))

    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=stage2) as m, \
            mock.patch("srmapp.study.evaluate_design", side_effect=AssertionError("no rating")), \
            mock.patch("srmapp.study.disk_low", lambda c: None):
        yield m


def test_magnetic_only_run_writes_every_stack_and_no_rated_line(tmp_path, fake_sweep):
    assert run_all(MAG, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)
    lines = read_lines(tmp_path / OUTPUT)
    designs = [d for d in lines if d["kind"] == "design"]
    assert designs and not [d for d in lines if d["kind"] == "rated"]
    assert all(d["magnetic_only"] and not d["loss_only"] for d in designs)
    assert all(d["single_pulse"] is False and d["phases_on_base"] is None for d in designs)   # NaN in the stand-in goals
    sections = {d["cross_section"] for d in designs}
    assert len(designs) == 3 * len(sections)
    for cs in sections:   # stacks 1 and 2 first, stack 0 last, with the time on stack 0 only
        mine = [d for d in designs if d["cross_section"] == cs]
        assert [d["stack_index"] for d in mine] == [1, 2, 0] and [d["id"] for d in mine][-1] == f"{cs}-s0"
        assert mine[0]["seconds"] == 0.0 and mine[2]["torque_base_nm"] == 1.0 and mine[2]["coupled_meets"] is True
    (w,) = winners(lines, MAG.finalists).values()
    assert w.winner is None and w.notes == (MAGNETIC_ONLY_NOTE,)
    assert [f.data["rank"] for f in w.finalists] == list(range(1, len(w.finalists) + 1)) and 0 < len(w.finalists) <= 2
    assert len({f.data["cross_section"] for f in w.finalists}) == len(w.finalists)
    assert len(export_setups(MAG, tmp_path)) == len(w.finalists)


def test_resume_after_a_stop_between_stacks_writes_no_duplicates(tmp_path, fake_sweep):
    assert run_all(MAG, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)
    path = tmp_path / OUTPUT
    full = path.read_bytes().split(b"\n")
    path.write_bytes(b"\n".join(full[:1]) + b"\n")   # only the first cross-section's stack-1 line survived
    calls = fake_sweep.call_count
    assert run_all(MAG, tmp_path, cache_dir=tmp_path / "c", workers=1, stop=lambda: False)
    lines = [d for d in read_lines(path) if d["kind"] == "design"]
    ids = [d["id"] for d in lines]
    assert len(ids) == len(set(ids)) == 3 * len({d["cross_section"] for d in lines})
    assert fake_sweep.call_count - calls == len({d["cross_section"] for d in lines})   # the cut section ran again
    assert ids[0].endswith("-s1") and ids[1].endswith("-s2") and ids[2].endswith("-s0")


def line(id_, cs, mass, torque, power, ripple, feasible=True, k=0):
    return DesignLine.from_dict(dict(id=id_, cross_section=cs, stack_index=k, magnetic_only=True, feasible=feasible, mass_kg=mass,
                                     torque_base_nm=torque, power_top_w=power, ripple=ripple, nominal_holds=True,
                                     hard_limit_failed=False))


def test_pareto_spread_picks_the_five_in_order_and_cuts_to_k():
    d = [line("light", "a", 1.0, 10.0, 100.0, 0.9),
         line("torque", "b", 3.0, 30.0, 110.0, 0.8),
         line("power", "c", 3.0, 12.0, 300.0, 0.8),
         line("smooth", "d", 3.0, 11.0, 105.0, 0.1),
         line("balanced", "e", 2.0, 25.0, 250.0, 0.3),
         line("dominated", "f", 3.5, 9.0, 90.0, 0.95),
         line("infeasible", "g", 0.5, 99.0, 999.0, 0.0, feasible=False)]
    got = [x.data["id"] for x in pareto_finalists(d, 5)]
    assert got == ["light", "torque", "power", "smooth", "balanced"]
    assert [x.data["id"] for x in pareto_finalists(d, 2)] == ["light", "torque"]
    assert [x.data["id"] for x in pick_finalists(d, 3)] == ["light", "torque", "power"]
    rated = [DesignLine.from_dict({**x.data, "magnetic_only": False, "em_peak_kw_per_kg": x.data["power_top_w"]})
             for x in d]   # a rated study keeps the stage-1 rule with goals
    assert [x.data["id"] for x in pick_finalists(rated, 2)] == ["power", "balanced"]


def test_pareto_spread_takes_one_line_per_cross_section():
    d = [line("a-s0", "a", 1.0, 10.0, 100.0, 0.5),
         line("a-s1", "a", 2.0, 40.0, 400.0, 0.4, k=1),   # the most torque, but its cross-section is taken
         line("b-s0", "b", 1.5, 30.0, 300.0, 0.45)]
    got = [x.data["id"] for x in pareto_finalists(d, 5)]
    assert got == ["a-s0", "b-s0"]


def test_pareto_spread_skips_lines_without_finite_goals():
    d = [line("a", "a", 1.0, 10.0, 100.0, math.nan), line("b", "b", 1.0, 10.0, 100.0, 0.3)]
    assert [x.data["id"] for x in pareto_finalists(d, 5)] == ["b"]


def test_stage_one_finalists_take_one_stack_per_cross_section():
    # a rated study with goals keeps the stage-1 order, but two stacks of one cross-section are one finalist
    rated = [DesignLine.from_dict({**x.data, "magnetic_only": False, "em_peak_kw_per_kg": x.data["power_top_w"]})
             for x in (line("a-s1", "a", 2.0, 40.0, 400.0, 0.4, k=1), line("a-s0", "a", 1.0, 10.0, 350.0, 0.5),
                       line("b-s0", "b", 1.5, 30.0, 300.0, 0.45), line("old", None, 1.5, 30.0, 200.0, 0.45))]
    assert [x.data["id"] for x in pick_finalists(rated, 3)] == ["a-s1", "b-s0", "old"]
    assert [x.data["id"] for x in pick_finalists(rated, 1)] == ["a-s1"]
