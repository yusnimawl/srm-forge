"""Software checks of the M03A decisions before a finite-element solve."""

import math
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from conftest import make_8_6

from srmapp import evaluate, limits, pipeline
from srmapp.mechanical import BearingSetup
from srmapp.requirements import Requirements
from srmapp.sizing.estimates import active_length, active_mass, coil_side_area
from srmapp.sizing.generator import Candidate
from srmapp.sizing.stage1 import stage1
from srmapp.wire import RectangularWire
from srmcore.maps import dataset
from srmcore.model.design import Design, MeshSettings, RegionMaterials


def _requirements(torque=2.0, **overrides):
    return Requirements(
        peak_torque_nm=torque,
        peak_power_w=torque * 100 * math.pi,
        base_speed_rpm=3000.0,
        **{"max_speed_rpm": 6000.0, **overrides},
    )


@pytest.fixture
def candidate():
    machine = make_8_6(materials=RegionMaterials(stator="10JNEX900", rotor="10JNEX900"))
    return Candidate(
        "8/6-a", Design(machine=machine, mesh=MeshSettings(preset="screening"))
    )


@pytest.fixture
def fake_map(monkeypatch):
    # An incomplete result stops before any winding scan or thermal work.
    build = Mock(return_value=SimpleNamespace(complete=False))
    monkeypatch.setattr(evaluate, "build_map", build)
    return build


def _provide_candidates(monkeypatch, *candidates):
    sample = Mock(return_value=(list(candidates), {}))
    monkeypatch.setattr(pipeline, "sample_candidates", sample)
    return sample


def _search(req=None, **settings):
    return pipeline.run_search(
        _requirements() if req is None else req,
        pipeline.SearchSettings(margin=1.0, thermal=False, **settings),
    )


@pytest.mark.parametrize("offset, admitted", [(-1, True), (0, True), (1, False)])
def test_frequency_is_screened_before_sampling(monkeypatch, offset, admitted):
    sample = _provide_candidates(monkeypatch)
    # Twelve rotor poles at 13,900 r/min give 2,780 Hz exactly.
    result = _search(
        _requirements(max_speed_rpm=13_900 + offset),
        pole_sets=((8, 6, 4), (16, 12, 4)),
    )
    assert ((16, 12, 4) in sample.call_args.kwargs["pole_sets"]) is admitted
    assert ("16/12" not in result.dropped_pole_sets) is admitted
    assert (8, 6, 4) in sample.call_args.kwargs["pole_sets"]


@pytest.mark.parametrize(
    "gate, offset, admitted",
    [
        (gate, offset, offset >= 0)
        for gate in ("rotor_stress", "bending", "bearing_speed")
        for offset in (-1, 0, 1)
    ],
)
def test_mechanical_gate_boundary_reaches_map(
    candidate, fake_map, monkeypatch, gate, offset, admitted
):
    _provide_candidates(monkeypatch, candidate)
    req = _requirements()
    if gate == "rotor_stress":
        # Hold the computed safety factor about the threshold for a given top speed.
        monkeypatch.setattr(
            limits,
            "rotor_stress",
            lambda *_: SimpleNamespace(
                status="ok", safety_factor=1.5 + offset * 0.001, check_speed_rpm=7200
            ),
        )
    elif gate == "bending":
        monkeypatch.setattr(limits, "first_bending_rpm", lambda *_: 7800 + offset)
    else:
        # Lowest grease set is NSK with a 30,420 r/min derated limit, so top is 25,350.
        req = _requirements(max_speed_rpm=25_350 - offset, bearing=BearingSetup())
        # Isolate the bearing decision while using the production mechanical gates.
        monkeypatch.setattr(
            limits,
            "rotor_stress",
            lambda *_: SimpleNamespace(
                status="ok", safety_factor=2, check_speed_rpm=30_420
            ),
        )
        monkeypatch.setattr(limits, "first_bending_rpm", lambda *_: 50_000)
    result = _search(req)
    assert result.sampled == 1
    assert fake_map.call_count == int(admitted)
    assert result.stage1_rejected == int(not admitted)
    assert result.limit_rejected == ({} if admitted else {gate: 1})


@pytest.mark.parametrize("gate", ["rotor_stress", "bending"])
def test_missing_mechanical_result_is_rejected_before_map(
    candidate, fake_map, monkeypatch, gate
):
    _provide_candidates(monkeypatch, candidate)
    if gate == "rotor_stress":
        monkeypatch.setattr(
            limits,
            "rotor_stress",
            lambda *_: SimpleNamespace(
                status="no_strength_data",
                check_speed_rpm=7200,
                note="missing strength data",
            ),
        )
    else:
        monkeypatch.setattr(limits, "first_bending_rpm", lambda *_: None)
    check = {
        x.name: x for x in limits.hard_limits(_requirements(), candidate.design.machine)
    }
    assert check[gate].status == "not_run" and check[gate].value is None
    result = _search()
    assert result.limit_rejected == {gate: 1}
    assert result.stage1_rejected == 1
    assert result.evaluations == ()
    fake_map.assert_not_called()


@pytest.mark.parametrize("gate", ["mass", "length", "torque", "winding_fit"])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_stage1_boundary_reaches_map(candidate, fake_map, monkeypatch, gate, offset):
    _provide_candidates(monkeypatch, candidate)
    machine = candidate.design.machine
    if gate == "mass":
        req = _requirements(max_mass_kg=active_mass(machine).iron + offset * 0.001)
        reason = "iron mass"
    elif gate == "length":
        req = _requirements(max_length_m=active_length(machine) + offset * 0.00001)
        reason = "total length"
    elif gate == "torque":
        bound = stage1(_requirements(), machine).torque_upper
        req = _requirements(torque=bound - offset * 0.001)
        reason = "torque upper bound"
    else:
        # Exactly one insulated conductor fits at equality. Keep the current
        # and torque demand low enough that only the slot-fit gate can reject it.
        wire = RectangularWire(width=0.004, height=0.004, insulation=0.0001)
        fill = wire.outer_area / coil_side_area(machine)
        req = _requirements(
            torque=0.01,
            wires=(wire,),
            phase_current_a=20.0,
            max_slot_fill=fill * (1 + offset * 0.001),
        )
        reason = "no winding meets"
    direct = stage1(req, machine)
    result = _search(req)
    assert direct.passes is (offset >= 0)
    if offset < 0:
        assert direct.reason.startswith(reason)
    else:
        assert direct.reason == ""
    if gate == "winding_fit":
        assert direct.mmf == (0.0 if offset < 0 else 20.0)
    assert result.stage1_rejected == int(offset < 0)
    assert result.limit_rejected == {}
    assert fake_map.call_count == int(offset >= 0)


def _numbered(candidate, label, stack, other_set=False):
    machine = candidate.design.machine
    changed = {"stack_length": stack}
    if other_set:
        changed.update(n_stator_poles=6, n_rotor_poles=4, n_phases=3)
    return replace(
        candidate,
        id=label,
        design=candidate.design.model_copy(
            update={"machine": machine.model_copy(update=changed)}
        ),
    )


@pytest.fixture
def queue(monkeypatch, candidate):
    items = [
        _numbered(candidate, f"candidate-{index}", 0.06 + 0.01 * index)
        for index in range(5)
    ]
    _provide_candidates(monkeypatch, *reversed(items))
    return items


def test_shortlist_truncates_before_third_map(queue, fake_map):
    fake_map.side_effect = [RuntimeError("first"), RuntimeError("second")]
    result = _search(shortlist=2)
    assert result.sampled == len(queue) and result.stage1_rejected == 0
    assert [e.id for e in result.evaluations] == [c.id for c in queue[:2]]
    assert [call.args[0] for call in fake_map.call_args_list] == [
        c.design for c in queue[:2]
    ]
    assert not result.cancelled and result.stopped == ""


def test_quota_counts_feasible_results_per_pole_set(candidate, monkeypatch):
    a, b, c = [
        _numbered(candidate, label, stack)
        for label, stack in zip("abc", (0.05, 0.06, 0.07))
    ]
    d = _numbered(candidate, "d", 0.08, other_set=True)
    _provide_candidates(monkeypatch, c, d, b, a)
    monkeypatch.setattr(
        limits,
        "rotor_stress",
        lambda *_: SimpleNamespace(status="ok", safety_factor=2, check_speed_rpm=7200),
    )
    stage2 = Mock(
        side_effect=lambda cand, *_args, **_kw: SimpleNamespace(
            id=cand.id, status="ok", feasible=cand != a, error=""
        )
    )
    monkeypatch.setattr(pipeline, "evaluate_stage2", stage2)
    progress = Mock()
    result = pipeline.run_search(
        _requirements(),
        pipeline.SearchSettings(margin=1.0, thermal=False, shortlist=4, per_pole_set=1),
        progress=progress,
    )
    assert result.sampled == 4 and result.stage1_rejected == 0
    assert [e.id for e in result.evaluations] == ["a", "d", "b"]
    assert [call.args[0].id for call in stage2.call_args_list] == ["a", "d", "b"]
    assert [call.args for call in progress.call_args_list] == [(1, 4), (2, 4), (3, 4)]


def test_cancellation_before_map_is_not_a_failure(queue, fake_map):
    result = pipeline.run_search(_requirements(), cancel=lambda: True)
    assert result.sampled == len(queue)
    assert result.cancelled and result.evaluations == () and result.stopped == ""
    fake_map.assert_not_called()


def test_incomplete_map_cancellation_keeps_previous_evaluation(queue, fake_map):
    fake_map.side_effect = [RuntimeError("first"), SimpleNamespace(complete=False)]
    progress = Mock()
    on_evaluation = Mock()
    result = pipeline.run_search(
        _requirements(),
        pipeline.SearchSettings(margin=1.0, thermal=False),
        progress=progress,
        on_evaluation=on_evaluation,
    )
    assert fake_map.call_count == 2
    assert result.cancelled and result.stopped == ""
    assert [e.id for e in result.evaluations] == [queue[0].id]
    progress.assert_called_once_with(1, len(queue))
    assert on_evaluation.call_count == 1


def test_repeated_failure_threshold_counts_nonconsecutive_failures(queue, fake_map):
    fake_map.side_effect = [
        RuntimeError("first"),
        ValueError("unrelated"),
        RuntimeError("second"),
        RuntimeError("third"),
    ]
    result = _search()
    assert fake_map.call_count == 4
    assert [e.id for e in result.evaluations] == [c.id for c in queue[:4]]
    assert [e.status for e in result.evaluations] == [
        "RuntimeError",
        "ValueError",
        "RuntimeError",
        "RuntimeError",
    ]
    assert (
        result.stopped == "stopped after 3 evaluations failed with RuntimeError: third"
    )
    assert not result.cancelled


@pytest.mark.parametrize(
    "changed", ["geometry", "current", "grid", "revision", "solver"]
)
def test_cached_only_invalidates_changed_map_provenance(
    candidate, fake_map, tmp_path, monkeypatch, changed
):
    req = _requirements()
    stage = stage1(req, candidate.design.machine)
    grid = evaluate.StageTwoGrid(n_angles=8, n_currents=8)
    solver = SimpleNamespace(name="synthetic", version="1")
    monkeypatch.setattr(evaluate, "make_solver", lambda _: solver)
    real_provenance = evaluate.provenance
    seen = []

    def provenance(*args):
        record = real_provenance(*args)
        seen.append(record)
        return record

    monkeypatch.setattr(evaluate, "provenance", provenance)
    lookup = {"n_angles": 8, "n_currents": 8, "cache_dir": tmp_path}
    assert evaluate.cached_raw_map(candidate.design, stage.i_map, **lookup) is None
    original = seen[-1]
    old_path = tmp_path / f"map_{dataset.provenance_hash(original)}.h5"
    old_path.touch()
    stored = SimpleNamespace(complete=True)
    monkeypatch.setattr(dataset, "read_map", lambda _: (stored, original))
    assert evaluate.cached_raw_map(candidate.design, stage.i_map, **lookup) is stored

    if changed == "geometry":
        machine = candidate.design.machine
        design = candidate.design.model_copy(
            update={
                "machine": machine.model_copy(
                    update={"air_gap": 1.01 * machine.air_gap}
                )
            }
        )
        candidate = replace(candidate, design=design)
    elif changed == "current":
        stage = replace(stage, i_map=stage.i_map * 1.01)
    elif changed == "grid":
        grid = replace(grid, n_currents=9)
    elif changed == "revision":
        monkeypatch.setattr(dataset, "ENGINE_REVISION", dataset.ENGINE_REVISION + 1)
    else:
        solver.version = "2"
    result = evaluate.evaluate_stage2(
        candidate,
        req,
        stage,
        grid=grid,
        cache_dir=tmp_path,
        map_cached_only=True,
        thermal=False,
    )
    assert result.status == evaluate.MAP_MISSING and not result.feasible
    new_path = tmp_path / f"map_{dataset.provenance_hash(seen[-1])}.h5"
    assert new_path != old_path
    new_path.touch()
    assert dataset.cached_map(tmp_path, seen[-1]) is None
    fake_map.assert_not_called()
