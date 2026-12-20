"""Study H replay checks. The field boundary is replaced in the orchestration tests."""
import json
import math
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from examples import polarity_iron_loss as exp
from srmapp.case import _fixed, map_key, map_request
from srmapp.losses import RegionLoss


def test_freeze_only_changes_winding_and_polarity():
    original = exp.read_setup(exp.SETUP)
    variants = exp.freeze(exp.SETUP)
    assert original.winding == "auto"
    a, g = variants.values()
    assert a.winding.model_dump() == dict(turns=59, paths=2, strands=1, wire=None)
    assert a == original.model_copy(update={"winding": a.winding})
    assert g.design.machine.coil_polarity == "grouped"
    assert a.design.machine.coil_polarity == "alternating"
    assert exp.normalized(g)["geometry"]["machine"]["coil_polarity"] == "grouped"
    assert a.design.mesh.preset == g.design.mesh.preset == "full"
    assert a.j_limit == g.j_limit == 2e7
    assert map_key(original) == map_key(a) != map_key(g)
    assert _fixed(a).resistance == pytest.approx(0.1006211)
    assert _fixed(a).current == 170
    assert _fixed(a) == _fixed(g)


@pytest.mark.parametrize("key,value", [("bus_voltage_v", 295), ("phase_current_a", 300)])
def test_reject_conflicting_drive(tmp_path, key, value):
    setup = json.loads(exp.SETUP.read_text())
    setup["drive"][key] = value
    path = tmp_path / exp.SETUP.name
    path.write_text(json.dumps(setup))
    with pytest.raises(ValueError):
        exp.freeze(path)


def test_quick_check_never_solves_and_round_trips(monkeypatch, tmp_path):
    monkeypatch.setattr(exp, "evaluate_design", lambda *a, **k: pytest.fail("started a solve"))
    assert exp.main(["--output", str(tmp_path)]) == 0
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["inputs"]["alternating"] != manifest["inputs"]["grouped"]
    assert manifest["iron_kg"] == pytest.approx(8.03648, abs=1e-5)
    assert manifest["active_kg"] == pytest.approx(9.04086, abs=1e-5)
    for name, inputs in exp.freeze(exp.SETUP).items():
        assert exp.read_setup(tmp_path / f"{name}.srm-setup.json") == inputs
    assert not (tmp_path / "results.json").exists()


def stroke(rpm, need, offset=0):
    currents = np.arange(12, dtype=float).reshape(3, 4) + offset
    return SimpleNamespace(
        angles=np.array([0., 0.35, 0.7]), currents=currents, rpm=rpm, required_nm=need,
        theta_on=0.3, theta_off=0.8, current_limit=90., passes=3, strength=1.,
        last_change=0.001, flux_residual=0.002, unsettled=False,
        loss_torque_nm=0.12 * need, torque_coupled_nm=need - 1 + offset,
        i_rms_phases=np.sqrt((currents**2).mean(axis=0)))


@pytest.mark.parametrize("change", [None, {"unsettled": True}, {"strength": 0.5}, {"required_nm": 9.9},
                                    {"flux_residual": math.nan}, {"last_change": 0.05}])
def test_reject_unreliable_stroke(change):
    c = stroke(3000, 10)
    if change is not None:
        vars(c).update(change)
    assert exp.rejection(None if change is None else c, 3000, 10)


def fake_loss(total=10.):
    return SimpleNamespace(
        iron={key: RegionLoss(i, 0, 0) for i, key in enumerate(exp.REGIONS, 1)},
        iron_w=total, cut_edge_rel=(-0.1, 0.2),
        sides=[SimpleNamespace(beyond=True, high_b_share=0.2, low_b_share=0)])


def test_iron_sum_and_warning():
    result = exp.loss_summary(fake_loss())
    assert result["iron_w"] == sum(result["regions_w"].values()) == 10
    assert result["warnings"]
    with pytest.raises(ValueError, match="sum"):
        exp.loss_summary(fake_loss(9.))


def test_replay_and_resume(monkeypatch, tmp_path):
    calls, fields, solves, imposed = [], [], [], []

    def evaluate(inputs, *, thermal, workers, cache_dir):
        assert thermal is False
        calls.append((inputs.design.machine.coil_polarity, cache_dir))
        return SimpleNamespace(status="ok", winding=replace(_fixed(inputs), current=133.28))

    def coupled(raw, ref, w, bus, rpm, need, **kw):
        assert bus == 355 and kw["max_passes"] == 12
        assert kw["static"] == ref.machine.coil_polarity
        solves.append((rpm, need))
        return stroke(rpm, need, int(kw["static"] == "grouped"))

    def replay(static, ref, w, **kw):
        assert static == "grouped"
        def solve(angles, currents, start):
            imposed.append(currents.copy())
            return SimpleNamespace(torque=np.array([20., 21., 22.]))
        return solve

    def losses(static, ref, angles, coil_currents, rpm, **kw):
        assert static == ref.machine.coil_polarity
        assert kw["cut_process"] == "unspecified"
        np.testing.assert_array_equal(angles, [0., 0.35, 0.7])
        fields.append((static, rpm, coil_currents.copy()))
        return fake_loss()

    monkeypatch.setattr(exp, "evaluate_design", evaluate)
    monkeypatch.setattr(exp, "build_map", lambda *a, **kw: object())
    monkeypatch.setattr(exp, "build_machine_mesh", lambda ref: ref.machine.coil_polarity)
    monkeypatch.setattr(exp, "coupled_stroke", coupled)
    monkeypatch.setattr(exp, "stroke_losses", losses)
    monkeypatch.setattr(exp, "fe_solve", replay)
    monkeypatch.setattr(exp, "check_space", lambda out: None)
    args = ["--run", "--output", str(tmp_path)]
    assert exp.main(args) == 0
    assert [k for k, _ in calls] == ["alternating", "grouped"]
    assert calls[0][1] != calls[1][1]
    assert len(solves) == 4 and solves[:2] == solves[2:]
    assert [p[1] for p in solves[:2]] == pytest.approx([27.69838898, 18.00395284])
    matrix = stroke(1, 1).currents
    assert len(fields) == 6 and len(imposed) == 2
    for current in imposed:
        np.testing.assert_array_equal(current, matrix)
    ref, _, _ = map_request(exp.freeze(exp.SETUP)["alternating"])
    for rpm, _ in solves[:2]:
        by_speed = [i for _, r, i in fields if r == rpm]
        np.testing.assert_allclose(by_speed, np.array([matrix, matrix+1, matrix])*59/(2*ref.machine.turns_per_pole))
    data = json.loads((tmp_path / "results.json").read_text())
    a = data["rows"]["alternating-base"]
    assert a["adjusted_nm"] == pytest.approx(solves[0][1]-1)
    assert a["em_nm"] == pytest.approx(1.12*solves[0][1]-1)
    assert a["adjusted_w"] == pytest.approx(a["adjusted_nm"]*a["rpm"]*math.pi/30)
    assert a["peak_a"] == [8., 9., 10., 11.]
    assert data["rows"]["imposed-top"]["em_nm"] == 21.
    assert not a["archive_matches"]
    report = (tmp_path / "comparison.md").read_text()
    assert "imposed currents" in report and "Archive difference" in report
    assert "stator teeth" in report and "Equal-output efficiency" in report
    assert data["comparisons"]["base"]["driven"]["delta_adjusted_nm"] == pytest.approx(1)
    assert exp.main(args) == 0
    assert len(fields) == 6 and len(calls) == 2
    data["rows"]["alternating-base"]["currents_a"][0][0] += 1
    (tmp_path / "results.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="damaged"):
        exp.main(args)
    monkeypatch.setattr(exp, "code_hash", lambda: "changed")
    with pytest.raises(ValueError, match="identity"):
        exp.main(args)


def test_missing_archive_cannot_fall_back_to_a_solve(monkeypatch, tmp_path):
    monkeypatch.setattr(exp, "build_map", lambda *a, **kw: pytest.fail("started a solve"))
    monkeypatch.setattr(exp, "evaluate_design", lambda *a, **kw: pytest.fail("started a solve"))
    with pytest.raises(FileNotFoundError, match="archive"):
        exp.main(["--output", str(tmp_path / "out"), "--archive-cache", str(tmp_path / "empty"),
                  "--replay-archive"])


def test_integrate_work_over_the_closed_loop_and_weight_irregular_angles():
    from examples.polarity_archive import check_work
    angles = np.array([0., 1., 3.])
    # The closing segment contributes -1 Wb A, and the other segments contribute 2.
    current = np.array([[0.], [2.], [1.]])
    psi = np.array([[0.], [2.], [2.]])
    result = check_work(angles, current, psi, np.array([0., 0., 4.]), 4.)
    assert result["loop_nm"] == pytest.approx(0.25)
    assert result["angle_weighted_nm"] == pytest.approx(1.5)


def test_missing_stroke_saved_and_only_unfinished_points_retried(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(exp, "evaluate_design", lambda i, **kw:
                        SimpleNamespace(status="ok", winding=replace(_fixed(i), current=133.28)))
    monkeypatch.setattr(exp, "build_map", lambda *a, **kw: object())
    monkeypatch.setattr(exp, "build_machine_mesh", lambda ref: None)
    monkeypatch.setattr(exp, "stroke_losses", lambda *a, **kw: fake_loss())
    monkeypatch.setattr(exp, "fe_solve", lambda *a, **kw: lambda *args: SimpleNamespace(torque=[2.]))
    def once(raw, ref, w, bus, rpm, need, **kw):
        calls.append(ref.machine.coil_polarity)
        return None if len(calls) == 1 else stroke(rpm, need)
    monkeypatch.setattr(exp, "coupled_stroke", once)
    monkeypatch.setattr(exp, "check_space", lambda out: None)
    args = ["--output", str(tmp_path), "--run"]
    assert exp.main(args) == 1
    saved = json.loads((tmp_path / "results.json").read_text())
    assert saved["rows"]["imposed-base"]["status"] == "unresolved"
    assert "base" not in saved["comparisons"]
    assert len(calls) == 4
    assert exp.main(args) == 0
    assert calls[4:] == ["alternating"]
    assert "no stroke at full request" in (tmp_path / "events.jsonl").read_text()


def test_reserve_space_for_existing_jobs(monkeypatch, tmp_path):
    monkeypatch.setattr(exp.shutil, "disk_usage", lambda p: SimpleNamespace(free=50_000_000_000))
    monkeypatch.setattr(exp, "evaluate_design", lambda *a, **kw: pytest.fail("started a solve"))
    with pytest.raises(OSError, match="60 GB"):
        exp.main(["--output", str(tmp_path), "--run"])



def test_missing_or_reduced_archive_point_is_rejected(monkeypatch, tmp_path):
    doc = json.loads(exp.REFERENCE.read_text())
    doc["points"][0]["ask_share"] = 0.95
    altered = tmp_path / "altered.json"
    altered.write_text(json.dumps(doc))
    monkeypatch.setattr(exp, "REFERENCE", altered)
    with pytest.raises(ValueError, match="archive"):
        exp.freeze(exp.SETUP)


def test_largest_regional_change_can_be_a_drop():
    a = exp.loss_summary(fake_loss()) | dict(adjusted_nm=10., em_nm=12., adjusted_w=1000.)
    g = a | dict(regions_w=a["regions_w"] | {"rotor_yoke": 1., "rotor_pole": 4.}, iron_w=8., adjusted_nm=9.)
    result = exp.comparison(a, g)
    assert result["largest_change"] == "rotor_yoke"
    assert result["delta_iron_w"] == -2 and result["delta_adjusted_nm"] == -1
