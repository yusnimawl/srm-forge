"""A section keeps the same geometry through rejection, evolution and refinement."""
import json

import pytest

from examples.shape_lab import refine, study
from examples.shape_lab.geometry import Shape


def test_rejected_trial_cannot_give_a_child_the_last_parents_files(tmp_path):
    path = tmp_path / "current.json"
    report = study.prepare(path, 24, [study.SEEDS[0], ("Invalid", Shape(rotor_arc_deg=14)), study.SEEDS[-1]])
    assert len(report["rejected"]) == 1
    parent = report["sections"][-1]
    files = [tmp_path / (parent["key"] + suffix) for suffix in (".json", ".dxf")]
    original = [f.read_bytes() for f in files]
    m = study.section(study.baseline(), Shape())
    child = study.store_section(path, len(report["sections"]), "Child", Shape(), m)
    assert [f.read_bytes() for f in files] == original
    assert [s["key"] for s in [*report["sections"], child]] == ["section-00", "section-01", "section-02"]


@pytest.mark.parametrize("suffix", [".json", ".dxf"])
def test_section_does_not_replace_files(tmp_path, suffix):
    path = tmp_path / "current.json"
    file = tmp_path / ("section-00" + suffix)
    file.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        study.prepare(path, 24, study.SEEDS[:1])
    assert file.read_bytes() == b"original"
    assert len(list(tmp_path.iterdir())) == 1


def test_refine_rejects_a_swapped_model_before_solving(tmp_path, monkeypatch):
    path = tmp_path / "current.json"
    report = study.prepare(path, 24, [study.SEEDS[0], study.SEEDS[-1]])
    report.update(state="finished", stacks=[55, 190], rms_cap=20)
    for s in report["sections"]:
        s.update(status="solved", notes=[])
    (tmp_path/"section-01.json").write_bytes((tmp_path/"section-00.json").read_bytes())
    monkeypatch.setattr(refine, "evaluate", lambda *args: pytest.fail("started a field solve"))
    with pytest.raises(ValueError, match="section-01"):
        refine.check(report, path, [1], 56, 1)
    assert not list(tmp_path.glob("*-fine.json"))


def test_snapshot_never_uses_a_section_filename(tmp_path):
    path = tmp_path / "section-00.json"
    with pytest.raises(ValueError, match="reserved"):
        study.prepare(path, 24, study.SEEDS[:1])
    assert not path.exists()


def test_snapshot_preserves_existing_sibling(tmp_path):
    sibling = tmp_path / "current.tmp"
    sibling.write_bytes(b"other project file")
    path = tmp_path / "current.json"
    study.publish({"state": "ready"}, path)
    assert sibling.read_bytes() == b"other project file"
    assert json.loads(path.read_text())["state"] == "ready"


def test_failed_generation_never_publishes_finished(tmp_path, monkeypatch):
    from examples.shape_lab import __main__ as cli

    path = tmp_path / "current.json"
    monkeypatch.setattr(cli, "SEEDS", study.SEEDS[:2])
    monkeypatch.setattr(cli.shutil, "disk_usage", lambda _: type("Space", (), {"free": 1e12}))
    monkeypatch.setattr(cli, "evaluate", lambda *args: dict(
        torque_nm=30., iron_w=70., stress_factor=3., ripple=.35, saliency=2.,
        rms_a=[60.]*4, flux_wb=.12, peak_a=100.))
    states = []
    def publish(report, file):
        states.append(report["state"])
        study.publish(report, file)
    monkeypatch.setattr(cli, "publish", publish)
    monkeypatch.setattr("sys.argv", ["shape_lab", "--output", str(path), "--stacks", "100", "130",
                                     "--solve", "--generations", "1", "--rms-cap", ".1"])
    with pytest.raises(ValueError, match="two survivors"):
        cli.main()
    report = json.loads(path.read_text())
    assert "finished" not in states
    assert report["state"] == "paused"
    assert [p["stack_mm"] for p in report["sections"][1]["options"]] == [100., 130.]
    assert report["stacks"] == [100., 130.]


def test_second_refinement_failure_preserves_live_evidence(tmp_path, monkeypatch):
    path = tmp_path / "current.json"
    report = study.prepare(path, 24, [study.SEEDS[0], study.SEEDS[-1]])
    report.update(state="finished", stacks=[55, 190], rms_cap=20)
    for s in report["sections"]:
        s.update(status="solved", notes=["Finer sampling (32 angles)"])
        (tmp_path / (s["key"]+"-fine.json")).write_text('{"samples":32}')
    study.publish(report, path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    calls = []
    def solve(*args):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("second section failed")
        return dict(torque_nm=30., iron_w=70., stress_factor=3., ripple=.35, saliency=2.,
                    rms_a=[60.]*4, flux_wb=.12, peak_a=100.)
    monkeypatch.setattr(refine, "evaluate", solve)
    monkeypatch.setattr("sys.argv", ["refine", str(path), "1"])
    with pytest.raises(RuntimeError, match="second section"):
        refine.main()
    assert len(calls) == 2
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize("interrupt", [False, True])
def test_publish_refinement_replaces_whole_batch_or_rolls_back(tmp_path, monkeypatch, interrupt):
    path = tmp_path / "current.json"
    sections = [dict(key=f"section-{i:02}", name=str(i), notes=[]) for i in range(2)]
    report = {"sections": sections}
    study.publish(report, path)
    original = path.read_bytes()
    first = tmp_path / "section-00-fine.json"
    first.write_text("old")
    second = tmp_path / "section-01-fine.json"
    checks = [dict(s, samples=56, ripple=.2) for s in sections]
    if interrupt:
        replace = type(path).replace
        def fail_at_report(self, target):
            if target == path:
                raise OSError("cannot replace report")
            return replace(self, target)
        monkeypatch.setattr(type(path), "replace", fail_at_report)
        with pytest.raises(OSError, match="cannot replace"):
            refine.publish_checks(path, original, report, checks)
        assert first.read_text() == "old" and not second.exists()
        assert path.read_bytes() == original
    else:
        refine.publish_checks(path, original, report, checks)
        assert [json.loads(p.read_bytes()) for p in [first, second]] == checks
        assert all("56 angles" in s["notes"][0] for s in json.loads(path.read_bytes())["sections"])
