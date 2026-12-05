import dataclasses
import fcntl
import inspect
import json
import math
import os
import shutil
import srmapp.bike_search
import signal
import sys
from unittest import mock
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from srmapp.bike_search import (MIN_FREE_BYTES, disk_low, prune_strokes, stroke_files, MAX_RATING_ATTEMPTS, export_setups, BikeSpec, DesignLine, RunKey, FINALISTS_PENDING, NO_FINALISTS, format_report, winners, append_line, design_line, main, read_lines, repair_tail,
                                requirements_for, finalist_inputs, run_all, run_hash, run_keys, settings_for, summary_line)
from srmcore.model.design import Design, MeshSettings
from srmapp.case import evaluate_design
from srmapp.cooling import CoolingSetup, EndSpray
from srmapp.stack import RATED_ALLOWANCE
from srmapp.drive.envelope import Envelope
from srmapp.evaluate import Evaluation
from srmapp.pipeline import PEAK_BAND_NOTE, SearchResult
from srmapp.thermal import RequirementCheck

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples"))
from bound_share import bike  # noqa: E402

NAN = float("nan")


@pytest.fixture(autouse=True)
def _enough_disk(monkeypatch):   # the test disk is small; tests of the low-disk stop patch it again
    monkeypatch.setattr("srmapp.bike_search.disk_low", lambda cache_dir: None)


REQ = dict(peak_power_w=30_000.0, bus_voltage_v=300.0, max_bus_voltage_v=420.0, max_outer_diameter_m=0.200,
           max_length_m=0.18, phase_current_a=170.0, switching_frequency_hz=20_000.0, continuous_power_w=12_000.0)


def spec(**kw):
    d = dict(wheel_rpm=1326.0, base_share=1 / 3, requirements=REQ, ratios=(8, 15),
             coolings={"jacket": CoolingSetup(), "jacket_spray": CoolingSetup(end_spray=EndSpray(inlet_c=60.0, flow_m3s=1e-5))},
             seeds=(0, 1), settings=dict(shortlist=10, preset="screening"))
    d.update(kw)
    return BikeSpec(**d)


def test_requirements_for_matches_bound_share_bike():
    got = requirements_for(spec(), 12.0, "jacket")
    assert got.model_copy(update={"cooling": CoolingSetup()}) == bike(12.0)


def test_spec_rejects_derived_fields():
    with pytest.raises(ValidationError):
        spec(requirements={**REQ, "max_speed_rpm": 1.0})
    with pytest.raises(ValidationError):
        spec(settings={"seed": 3})


def test_run_keys_order():
    keys = run_keys(spec())
    assert len(keys) == 8
    assert all(k.ratio == 8 for k in keys[:4])
    assert [k.cooling for k in keys[:4]] == ["jacket", "jacket_spray"] * 2


def test_run_hash_changes_with_requirements_and_settings():
    s = spec()
    req, st = requirements_for(s, 8, "jacket"), settings_for(s, 0)
    h = run_hash(req, st)
    assert h == run_hash(req, st)
    assert h != run_hash(req.model_copy(update={"peak_power_w": 31_000.0}), st)
    assert h != run_hash(req, settings_for(spec(settings=dict(shortlist=11, preset="screening")), 0))


def test_spec_takes_stack_solve():
    smoke = BikeSpec.model_validate_json(Path("examples/bike_search_smoke.json").read_text())
    s = settings_for(smoke, 0)
    assert s.stack_solve and s.rated_allowance == RATED_ALLOWANCE
    off = smoke.model_copy(update={"settings": {k: v for k, v in smoke.settings.items() if k != "stack_solve"}})
    req = requirements_for(smoke, 15, "jacket")
    assert run_hash(req, s) != run_hash(req, settings_for(off, 0))


def test_full_spec_takes_stack_solve():
    assert settings_for(BikeSpec.model_validate_json(Path("examples/bike_search.json").read_text()), 0).stack_solve


def test_design_line_round_trip(srm_8_6):
    design = Design(machine=srm_8_6, mesh=MeshSettings(preset="screening"))
    check = RequirementCheck(True, None, (), (), ())
    ev = Evaluation("c1", design, "ok", "", 5.0, None, 1.0, 1.0, 1.0, 1.0, 1.0, False, None, None,
                    nominal_check=check)
    line = design_line(ev, RunKey(8.0, "jacket", 0), "abc", 1.5)
    json.dumps(line, allow_nan=False)
    assert line["rated_continuous_kw_per_kg"] is None and line["winding"] is None
    d = DesignLine.from_dict(line)
    assert d.nominal_holds is True and math.isnan(d.rated_continuous_kw_per_kg)


def test_read_lines_drops_torn_tail_and_repair_truncates(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text('{"a": 1}\n{"a": 2}\n{"kind": "des')
    assert len(read_lines(p)) == 2
    repair_tail(p)
    assert p.read_text().endswith("\n") and len(p.read_text().splitlines()) == 2
    append_line(p, {"a": 3})
    assert len(read_lines(p)) == 3
    assert read_lines(tmp_path / "none.jsonl") == []


def test_read_lines_bad_middle_line_raises(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text('{"a": 1}\nnot json\n{"a": 3}\n')
    with pytest.raises(ValueError, match="line 2"):
        read_lines(p)


def test_summary_line_counts_new_evaluations_only(srm_8_6):
    design = Design(machine=srm_8_6, mesh=MeshSettings(preset="screening"))
    ev = Evaluation("c1", design, "ok", "", 5.0, None, 1.0, 1.0, 1.0, 1.0, 1.0, False, None, None)
    result = SearchResult(requirements=requirements_for(spec(), 8, "jacket"), sampled=10, dropped={},
                          stage1_rejected=2, evaluations=(ev,), cancelled=False)
    line = summary_line(result, RunKey(8.0, "jacket", 0), "abc", skipped=3)
    json.dumps(line, allow_nan=False)
    assert line["evaluated"] == 1 and line["skipped"] == 3


def test_read_lines_bad_terminated_last_line_raises_and_repair_keeps_it(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text('{"a": 1}\nnot json\n')
    with pytest.raises(ValueError, match="line 2"):
        read_lines(p)
    repair_tail(p)
    assert p.read_text().endswith("not json\n")


def _bspec(**kw):
    d = dict(wheel_rpm=9000.0, base_share=1 / 3, requirements=dict(peak_power_w=kw.pop("peak_power_w", 630.0)),
             ratios=(1.0,), coolings={"jacket": CoolingSetup(),
                                      "jacket_spray": CoolingSetup(end_spray=EndSpray(inlet_c=60.0, flow_m3s=1e-5))},
             seeds=(1,), settings=dict(n_candidates=12, shortlist=3))
    d.update(kw)
    return BikeSpec(**d)


class Fake:
    def __init__(self, hook=None):
        self.calls, self.hook = [], hook

    def __call__(self, candidate, req, stage, **kw):
        self.calls.append((candidate.id, req.cooling.end_spray is not None))
        status = "ok"
        if self.hook:
            status = self.hook(len(self.calls)) or "ok"
        nan = float("nan")
        env = Envelope(*([np.zeros(2)] * 9), None, *([np.zeros(2)] * 3))
        return Evaluation(candidate.id, candidate.design, status, "", stage.mass.total, None, 1.2, 1.1, 5500.0,
                          5.5 / stage.mass.total, 0.9, status == "ok", env, None,
                          em_peak_kw_per_kg=5.5 / stage.mass.total)


def _run(tmp_path, spec, fake, stop=lambda: False):
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=fake):
        return run_all(spec, tmp_path, cache_dir=tmp_path / "cache", workers=1, stop=stop)


def _lines(tmp_path):
    return [json.loads(x) for x in (tmp_path / "search.jsonl").read_text().splitlines()]


def test_run_writes_one_line_per_design_and_a_summary_per_run(tmp_path):
    assert _run(tmp_path, _bspec(), Fake())
    lines = _lines(tmp_path)
    assert [x["kind"] for x in lines] == ["design"] * 3 + ["run"] + ["design"] * 3 + ["run"]


def test_coolings_share_the_designs(tmp_path):
    fake = Fake()
    _run(tmp_path, _bspec(), fake)
    first, second = fake.calls[:3], fake.calls[3:]
    assert [c[0] for c in first] == [c[0] for c in second]
    assert not any(c[1] for c in first) and all(c[1] for c in second)


def test_resume_after_partial_run_writes_no_duplicates(tmp_path):
    ref = tmp_path / "ref"
    ref.mkdir()
    _run(ref, _bspec(), Fake())
    want = [(x["kind"], x.get("id")) for x in _lines(ref)]
    state = {}
    stopper = Fake(hook=lambda n: state.update(stop=True) if n == 2 else None)
    assert not _run(tmp_path, _bspec(), stopper, stop=lambda: state.get("stop", False))
    assert [x["kind"] for x in _lines(tmp_path)] == ["design"]
    fake = Fake()
    assert _run(tmp_path, _bspec(), fake)
    assert [(x["kind"], x.get("id")) for x in _lines(tmp_path)] == want
    assert len(fake.calls) == 5      # 6 designs in all, 1 already written


def test_finished_output_is_not_rerun(tmp_path):
    _run(tmp_path, _bspec(), Fake())
    before = (tmp_path / "search.jsonl").read_bytes()
    fake = Fake()
    assert _run(tmp_path, _bspec(), fake)
    assert fake.calls == [] and (tmp_path / "search.jsonl").read_bytes() == before


def test_changed_spec_is_refused(tmp_path):
    _run(tmp_path, _bspec(), Fake())
    with pytest.raises(SystemExit, match="run_hash") as e:
        _run(tmp_path, _bspec(peak_power_w=700.0), Fake())
    assert "1.0" in str(e.value)


def _spec_file(tmp_path):
    p = tmp_path / "spec.json"
    p.write_text(_bspec().model_dump_json())
    return str(p)


def test_lock_refuses_second_process(tmp_path, monkeypatch):
    monkeypatch.setattr("srmapp.bike_search.VOLATILE_ROOT", tmp_path / "volatile")
    out = tmp_path / "out"
    out.mkdir()
    with open(out / "lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        with pytest.raises(SystemExit, match="another bike search"):
            main(["run", _spec_file(tmp_path), str(out)])


def test_tmp_cache_dir_refused(tmp_path):
    with pytest.raises(SystemExit, match="/tmp"):
        main(["run", _spec_file(tmp_path), str(tmp_path / "out"), "--cache-dir", "/tmp/x"])


def test_sigterm_writes_no_line_for_the_design_in_flight(tmp_path, monkeypatch):
    monkeypatch.setattr("srmapp.bike_search.VOLATILE_ROOT", tmp_path / "volatile")
    def hook(n):
        if n == 2:
            os.kill(os.getpid(), signal.SIGTERM)
            return "WorkerCrashed"
    before = (signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT))
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=Fake(hook)):
        with pytest.raises(SystemExit) as e:
            main(["run", _spec_file(tmp_path), str(tmp_path / "out"), "--workers", "1"])
    assert e.value.code == 128 + signal.SIGTERM
    assert (signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)) == before
    lines = [json.loads(x) for x in (tmp_path / "out" / "search.jsonl").read_text().splitlines()]
    assert [x["kind"] for x in lines] == ["design"]


def _dl(i, ratio, cooling, seed, mass, cont=1.0, feasible=True, nominal=False):
    return dict(kind="design", ratio=ratio, cooling=cooling, seed=seed, id=i, pole_set="8/6", od_m=0.15, stack_m=0.05,
                mass_kg=mass, feasible=feasible, rated_continuous_kw_per_kg=cont, rated_peak_kw_per_kg=cont,
                nominal_continuous_kw_per_kg=cont, nominal_peak_kw_per_kg=cont, nominal_holds=nominal,
                hard_limit_failed=False)


def _run_line(ratio, cooling, seed, stopped=""):
    return dict(kind="run", ratio=ratio, cooling=cooling, seed=seed, stopped=stopped)


def test_winner_rule_equals_search_result():
    from test_app_pipeline import _evs
    nan = float("nan")
    for rows in [((True, 3.0, 1.0, None), (True, 2.0, 2.0, None), (False, 1.0, 5.0, None)),
                 ((True, 2.0, 1.0, None), (False, 1.0, nan, True))]:
        res = _evs(*rows)
        key = RunKey(8.0, "jacket", 0)
        lines = [design_line(e, key, "h", 0.0) for e in res.evaluations]
        w = winners(lines)[(8.0, "jacket")]
        assert (w.winner.data["id"] if w.winner else None) == (res.recommendation.id if res.recommendation else None)
        assert [d.data["id"] for d in w.margin_sensitive] == [e.id for e in res.margin_sensitive()]
        assert w.notes == res.notes


def _lo(i, mass, kind="design", rank=None, **kw):
    d = _dl(i, 8, "jacket", 0, mass, **kw)
    return {**d, "kind": kind, "loss_only": True, "rank": rank, "em_peak_kw_per_kg": 4.0, "continuous_loss_w_per_kg": 90.0}


def test_winner_comes_from_rated_lines():
    lines = [_lo("A", 1.0), _lo("B", 2.0), _lo("B", 2.0, "rated", 1)]
    w = winners(lines)[(8, "jacket")]
    assert w.winner.data["id"] == "B" and not w.pending and [f.data["id"] for f in w.finalists] == ["B"]


def test_pending_finalists_have_no_winner():
    w = winners([_lo("A", 1.0), _lo("B", 2.0)])[(8, "jacket")]
    assert w.winner is None and w.pending and w.finalists == ()
    assert FINALISTS_PENDING in format_report({(8, "jacket"): w})


def test_no_feasible_design_is_not_pending():
    w = winners([_lo("A", 1.0, feasible=False), _lo("B", 2.0, feasible=False)])[(8, "jacket")]
    assert w.winner is None and not w.pending
    text = format_report({(8, "jacket"): w})
    assert NO_FINALISTS in text and FINALISTS_PENDING not in text


def test_rated_lines_without_feasible_one_have_no_winner_and_no_note():
    lines = [_lo("A", 1.0), _lo("A", 1.0, "rated", 1, feasible=False)]
    w = winners(lines)[(8, "jacket")]
    assert w.winner is None and not w.pending
    text = format_report({(8, "jacket"): w})
    assert NO_FINALISTS not in text and FINALISTS_PENDING not in text


def test_report_lists_finalists():
    lines = [_lo("A", 1.0), _lo("B", 2.0), _lo("B", 2.0, "rated", 2), _lo("A", 1.0, "rated", 1)]
    text = format_report(winners(lines))
    assert "EM peak kW/kg" in text and "continuous loss W/kg" in text
    ls = [x for x in text.splitlines() if x.startswith("8 / jacket #")]
    assert ls[0].startswith("8 / jacket #1: A EM peak 4.00 kW/kg, loss 90 W/kg, rated 1.00 / 1.00 kW/kg, worst case - / - kW/kg, feasible=True")
    assert ls[1].startswith("8 / jacket #2: B") and len(ls) == 2


def test_finalist_line_takes_em_peak_and_loss_from_the_design_line():
    rated = {**_lo("A", 1.0, "rated", 1), "em_peak_kw_per_kg": 9.0, "continuous_loss_w_per_kg": None}
    text = format_report(winners([_lo("A", 1.0), rated]))
    line = next(x for x in text.splitlines() if x.startswith("8 / jacket #1"))
    assert "EM peak 4.00 kW/kg, loss 90 W/kg" in line


def test_old_lines_still_report():
    text = format_report(winners([_dl("a", 8, "jacket", 0, 2.0)]))
    row = next(x for x in text.splitlines() if x.startswith("EM peak kW/kg"))
    assert row.split()[-1] == "-" and "#" not in text


def test_winners_pool_seeds_per_ratio_and_cooling():
    lines = [_dl("a", 8, "jacket", 0, 3.0), _dl("b", 8, "jacket", 1, 2.0), _dl("b", 8, "jacket", 1, 2.0),
             _dl("c", 15, "jacket", 0, 5.0), _dl("d", 15, "jacket", 1, 4.0), _dl("e", 8, "spray", 0, 6.0),
             _run_line(8, "jacket", 0), _run_line(8, "jacket", 1, "same failure")]
    ws = winners(lines)
    assert {k: w.winner.data["id"] for k, w in ws.items()} == {(8, "jacket"): "b", (15, "jacket"): "d", (8, "spray"): "e"}
    w = ws[(8, "jacket")]
    assert w.evaluated == 2 and w.seeds_finished == (0, 1) and w.stopped == ("same failure",)
    assert w.winner.data["seed"] == 1


def test_report_lists_ratios_side_by_side():
    lines = [_dl("a", 15, "jacket", 0, 3.0), _dl("b", 8, "jacket", 0, 2.0),
             _dl("x", 30, "jacket", 0, 1.0, cont=NAN, feasible=False),
             _dl("y", 30, "jacket", 0, 0.5, cont=NAN, feasible=False, nominal=True),
             _dl("z", 30, "jacket", 0, 2.0), ]
    text = format_report(winners(lines))
    head = text.splitlines()[0]
    assert head.index("8 / jacket") < head.index("15 / jacket") < head.index("30 / jacket")
    assert "lighter designs fail only the rated set: y" in text
    assert text.count(PEAK_BAND_NOTE) == 1
    none_only = format_report(winners([_dl("x", 8, "jacket", 0, 1.0, cont=NAN, feasible=False)]))
    assert "none" in none_only


def test_report_ignores_torn_tail(tmp_path, capsys):
    p = tmp_path / "search.jsonl"
    append_line(p, _dl("a", 8, "jacket", 0, 2.0))
    with open(p, "ab") as fh:
        fh.write(b'{"kind": "des')
    before = p.read_bytes()
    main(["report", str(tmp_path)])
    assert "8 / jacket" in capsys.readouterr().out
    assert p.read_bytes() == before and not (tmp_path / "lock").exists()


def test_example_specs_load():
    ex = Path(__file__).resolve().parents[2] / "examples"
    smoke = BikeSpec.model_validate_json((ex / "bike_search_smoke.json").read_text())
    full = BikeSpec.model_validate_json((ex / "bike_search.json").read_text())
    assert len(run_keys(smoke)) == 1 and len(run_keys(full)) == 6
    assert smoke.loss_only and full.loss_only
    assert smoke.finalists == 2 and full.finalists == 5
    assert requirements_for(full, 12, "jacket").model_copy(update={"cooling": CoolingSetup()}) == bike(12.0)


class FakeRate:
    def __init__(self, hook=None):
        self.calls, self.hook = [], hook

    def __call__(self, inputs, *, case_id, **kw):
        inspect.signature(evaluate_design).bind(inputs, case_id=case_id, **kw)   # a signature mismatch fails here
        self.calls.append((case_id, inputs.requirements.cooling, inputs.winding))
        status = (self.hook(len(self.calls)) if self.hook else None) or "ok"
        return Evaluation(case_id, inputs.design, status, "", 5.0, None, 1.2, 1.1, 5500.0, 1.0, 0.9,
                          status == "ok", None, None)


def _run_loss(tmp_path, spec, rate, stop=lambda: False):
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=Fake()), \
            mock.patch("srmapp.bike_search.evaluate_design", side_effect=rate):
        return run_all(spec, tmp_path, cache_dir=tmp_path / "cache", workers=1, stop=stop)


def _lspec(**kw):
    return _bspec(loss_only=True, finalists=2, coolings={"jacket": CoolingSetup()}, **kw)


def test_loss_only_spec_sets_the_settings():
    s = settings_for(_bspec(loss_only=True), 1)
    assert s.thermal is False and s.loss_only is True
    assert settings_for(_bspec(), 1).loss_only is False


def test_finalists_rated_after_the_ratio(tmp_path):
    rate = FakeRate()
    assert _run_loss(tmp_path, _lspec(), rate)
    lines = _lines(tmp_path)
    rated = [x for x in lines if x["kind"] == "rated"]
    designs = sorted((x for x in lines if x["kind"] == "design"), key=lambda x: -x["em_peak_kw_per_kg"])
    assert [x["rank"] for x in rated] == [1, 2]
    assert [x["id"] for x in rated] == [x["id"] for x in designs[:2]]
    assert all(c[2] == "auto" for c in rate.calls)
    kinds = [x["kind"] for x in lines]
    assert kinds.index("rated") > kinds.index("run")


def test_finalists_resume_rates_only_the_missing(tmp_path):
    state = {}
    first = FakeRate(hook=lambda n: state.update(stop=True) if n == 2 else None)
    assert not _run_loss(tmp_path, _lspec(), first, stop=lambda: state.get("stop", False))
    assert [x["rank"] for x in _lines(tmp_path) if x["kind"] == "rated"] == [1]
    second = FakeRate()
    assert _run_loss(tmp_path, _lspec(), second)
    rated = [x for x in _lines(tmp_path) if x["kind"] == "rated"]
    assert [x["rank"] for x in rated] == [1, 2]
    assert [c[0] for c in second.calls] == [rated[1]["id"]]


def test_failed_finalist_is_not_rated_again(tmp_path):
    assert _run_loss(tmp_path, _lspec(), FakeRate(hook=lambda n: "RuntimeError"))
    assert all(x["status"] == "RuntimeError" for x in _lines(tmp_path) if x["kind"] == "rated")
    again = FakeRate()
    assert _run_loss(tmp_path, _lspec(), again)
    assert again.calls == []


def test_fewer_feasible_than_finalists(tmp_path):
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=Fake(hook=lambda n: None if n == 1 else "NoStroke")), \
            mock.patch("srmapp.bike_search.evaluate_design", side_effect=FakeRate()):
        assert run_all(_lspec(), tmp_path, cache_dir=tmp_path / "cache", workers=1, stop=lambda: False)
    assert len([x for x in _lines(tmp_path) if x["kind"] == "rated"]) == 1


def test_rated_mode_has_no_finalist_phase(tmp_path):
    rate = FakeRate()
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=Fake()), \
            mock.patch("srmapp.bike_search.evaluate_design", side_effect=rate):
        assert run_all(_bspec(), tmp_path, cache_dir=tmp_path / "cache", workers=1, stop=lambda: False)
    assert rate.calls == []


def test_finalist_inputs_rebuild_the_case(tmp_path):
    _run_loss(tmp_path, _lspec(), FakeRate())
    line = next(x for x in _lines(tmp_path) if x["kind"] == "design")
    inp = finalist_inputs(_lspec(), line)
    assert inp.requirements == requirements_for(_lspec(), line["ratio"], line["cooling"])
    assert inp.design == Design.model_validate(line["design"])


def _setup_files(tmp_path):
    return sorted(str(x.relative_to(tmp_path)) for x in (tmp_path / "setups").glob("*"))


def test_export_writes_finalists_and_winner(tmp_path):
    class Light(FakeRate):
        def __call__(self, inputs, *, case_id, **kw):
            ev = super().__call__(inputs, case_id=case_id, **kw)
            return dataclasses.replace(ev, mass_kg=5.0 - len(self.calls), rated_continuous_kw_per_kg=1.0,
                                   rated_peak_kw_per_kg=1.0)
    assert _run_loss(tmp_path, _lspec(), Light())
    rated = sorted((x for x in _lines(tmp_path) if x["kind"] == "rated"), key=lambda x: x["rank"])
    paths = export_setups(_lspec(), tmp_path)
    names = [f"setups/r1-jacket-{x['rank']}-{x['id']}.srm-setup.json" for x in rated]
    assert sorted(str(p.relative_to(tmp_path)) for p in paths) == sorted(names + ["setups/r1-jacket-winner.srm-setup.json"])
    assert _setup_files(tmp_path) == sorted(names + ["setups/r1-jacket-winner.srm-setup.json"])
    win = (tmp_path / "setups/r1-jacket-winner.srm-setup.json").read_bytes()
    assert win == (tmp_path / names[1]).read_bytes()
    doc = json.loads(win)
    assert doc["schema"] == "srm-setup" and doc["winding"]["mode"] == "auto" and doc["winding"]["fixed"] is None
    assert "search" not in doc


def test_export_without_winner_writes_no_winner_file(tmp_path):
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=Fake(hook=lambda n: "NoStroke")):
        run_all(_bspec(), tmp_path, cache_dir=tmp_path / "cache", workers=1, stop=lambda: False)
    assert export_setups(_bspec(), tmp_path) == []


def test_export_command_matches_run(tmp_path):
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(_lspec().model_dump_json())
    out = tmp_path / "out"
    out.mkdir()
    _run_loss(out, _lspec(), FakeRate())
    before = {p.name: p.read_bytes() for p in (out / "setups").glob("*")}
    assert before
    for p in (out / "setups").glob("*"):
        p.unlink()
    main(["export", str(spec_file), str(out)])
    assert {p.name: p.read_bytes() for p in (out / "setups").glob("*")} == before


def test_raising_finalist_is_written_failed_and_not_retried(tmp_path):
    class Boom(FakeRate):
        def __call__(self, inputs, *, case_id, **kw):
            super().__call__(inputs, case_id=case_id, **kw)
            raise RuntimeError("boom")
    boom = Boom()
    assert _run_loss(tmp_path, _lspec(), boom)
    rated = [x for x in _lines(tmp_path) if x["kind"] == "rated"]
    assert [x["rank"] for x in rated] == [1, 2] and len(boom.calls) == 2
    assert all(x["status"] == "RuntimeError" and not x["feasible"] and x["error"] == "boom" for x in rated)
    again = FakeRate()
    assert _run_loss(tmp_path, _lspec(), again)
    assert again.calls == []


def test_keyboard_interrupt_is_not_caught(tmp_path):
    class Stop(FakeRate):
        def __call__(self, inputs, *, case_id, **kw):
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        _run_loss(tmp_path, _lspec(), Stop())


def test_finalist_inputs_carry_the_search_limits(tmp_path):
    spec = _lspec()
    _run_loss(tmp_path, spec, FakeRate())
    line = next(x for x in _lines(tmp_path) if x["kind"] == "design")
    got, want = finalist_inputs(spec, line).search_settings(), settings_for(spec, line["seed"])
    for k in ("margin", "j_peak", "j_limit", "j_peak_max", "preset", "materials", "grid"):
        assert getattr(got, k) == getattr(want, k), k


def test_loss_only_spec_refuses_a_grid_setting():
    with pytest.raises(ValidationError, match="grid"):
        _bspec(loss_only=True, settings=dict(grid=1))


def test_export_refuses_lines_of_another_spec(tmp_path):
    _run_loss(tmp_path, _lspec(), FakeRate())
    other = _lspec(requirements=dict(peak_power_w=700.0))
    with pytest.raises(ValueError, match="not written with this spec"):
        export_setups(other, tmp_path)


def test_rated_mode_winner_export(tmp_path):
    class Rated(Fake):
        def __call__(self, candidate, req, stage, **kw):
            return dataclasses.replace(super().__call__(candidate, req, stage, **kw), rated_continuous_kw_per_kg=1.0,
                                       rated_peak_kw_per_kg=1.0)
    _run(tmp_path, _bspec(coolings={"jacket": CoolingSetup()}), Rated())
    paths = export_setups(_bspec(coolings={"jacket": CoolingSetup()}), tmp_path)
    assert _setup_files(tmp_path) == ["setups/r1-jacket-winner.srm-setup.json"]
    assert [str(p.relative_to(tmp_path)) for p in paths] == _setup_files(tmp_path)


def test_partly_rated_finalists_are_pending(tmp_path):
    state = {}
    first = FakeRate(hook=lambda n: state.update(stop=True) if n == 2 else None)
    _run_loss(tmp_path, _lspec(), first, stop=lambda: state.get("stop", False))
    lines = read_lines(tmp_path / "search.jsonl")
    assert not winners(lines)[(1.0, "jacket")].pending    # without the spec the count is unknown
    w = winners(lines, 2)[(1.0, "jacket")]
    assert w.pending and w.rated_of == (1, 2)
    assert "loss-only search: 1 of 2 finalists rated" in format_report({(1.0, "jacket"): w})
    _run_loss(tmp_path, _lspec(), FakeRate())
    assert not winners(read_lines(tmp_path / "search.jsonl"), 2)[(1.0, "jacket")].pending


def test_crashed_finalist_is_rated_again_on_resume(tmp_path):
    assert _run_loss(tmp_path, _lspec(), FakeRate(hook=lambda n: "WorkerCrashed" if n == 1 else None))
    lines = _lines(tmp_path)
    (inter,) = [x for x in lines if x["kind"] == "interrupted"]
    assert inter["rank"] == 1 and inter["status"] == "WorkerCrashed"
    assert [x["rank"] for x in lines if x["kind"] == "rated"] == [2]
    again = FakeRate()
    assert _run_loss(tmp_path, _lspec(), again)
    assert [c[0] for c in again.calls] == [inter["id"]]
    assert sorted(x["rank"] for x in _lines(tmp_path) if x["kind"] == "rated") == [1, 2]


def test_crash_cap_writes_a_failed_line(tmp_path):
    for n in range(MAX_RATING_ATTEMPTS):
        assert _run_loss(tmp_path, _lspec(), FakeRate(hook=lambda k: "WorkerCrashed"))
        assert len([x for x in _lines(tmp_path) if x["kind"] == "rated"]) == (2 if n == MAX_RATING_ATTEMPTS - 1 else 0)
    rated = [x for x in _lines(tmp_path) if x["kind"] == "rated"]
    assert all(x["status"] == "WorkerCrashed" and x["error"].startswith("WorkerCrashed in 3 attempts") for x in rated)
    assert len([x for x in _lines(tmp_path) if x["kind"] == "interrupted"]) == 2 * (MAX_RATING_ATTEMPTS - 1)
    again = FakeRate()
    assert _run_loss(tmp_path, _lspec(), again) and again.calls == []


def test_raised_memory_error_is_an_interruption(tmp_path):
    class Oom(FakeRate):
        def __call__(self, inputs, *, case_id, **kw):
            super().__call__(inputs, case_id=case_id, **kw)
            raise MemoryError("no memory")
    assert _run_loss(tmp_path, _lspec(), Oom())
    lines = _lines(tmp_path)
    assert not [x for x in lines if x["kind"] == "rated"]
    assert [x["status"] for x in lines if x["kind"] == "interrupted"] == ["MemoryError", "MemoryError"]


def test_crash_while_stopping_writes_nothing(tmp_path):
    state = {}
    rate = FakeRate(hook=lambda n: state.update(stop=True) or "WorkerCrashed")
    assert not _run_loss(tmp_path, _lspec(), rate, stop=lambda: state.get("stop", False))
    assert not [x for x in _lines(tmp_path) if x["kind"] in ("rated", "interrupted")]


def test_interrupted_line_leaves_report_and_export_working(tmp_path):
    spec = _lspec()
    assert _run_loss(tmp_path, spec, FakeRate(hook=lambda n: "WorkerCrashed" if n == 1 else None))
    (w,) = winners(_lines(tmp_path), spec.finalists).values()
    assert w.pending and w.rated_of == (1, 2)
    export_setups(spec, tmp_path)
    main(["report", str(tmp_path)])


def test_design_line_carries_the_worst_case(srm_8_6):
    design = Design(machine=srm_8_6, mesh=MeshSettings(preset="screening"))
    stack = RequirementCheck(True, None, (), (), (), headroom_k=4.0)
    worst = RequirementCheck(False, 9000.0, (), (), (), reason="HOT_SPOT_ABOVE", headroom_k=-2.5)
    ev = Evaluation("c1", design, "ok", "", 5.0, None, 1.0, 1.0, 1.0, 1.0, 1.0, False, None, None,
                    thermal_check=stack, worst_check=worst, worst_continuous_kw_per_kg=2.0, worst_peak_kw_per_kg=3.0)
    line = design_line(ev, RunKey(8.0, "jacket", 0), "abc", 1.5)
    json.dumps(line, allow_nan=False)
    assert (line["worst_continuous_kw_per_kg"], line["worst_peak_kw_per_kg"]) == (2.0, 3.0)
    assert line["worst_holds"] is False and line["thermal_headroom_k"] == 4.0 and line["worst_headroom_k"] == -2.5


def test_report_shows_worst_case_columns_and_dashes_for_old_lines():
    new = dict(_dl("a", 8, "jacket", 0, 2.0), worst_continuous_kw_per_kg=1.5, worst_peak_kw_per_kg=2.5)
    rows = format_report(winners([new])).splitlines()
    names = [r.split("  ")[0] for r in rows]
    i = names.index("worst-case continuous kW/kg")
    assert names[i - 1] == "rated peak kW/kg" and names[i + 1] == "worst-case peak kW/kg"
    assert rows[i].split()[-1] == "1.50" and rows[i + 1].split()[-1] == "2.50"
    old = format_report(winners([_dl("a", 8, "jacket", 0, 2.0)])).splitlines()
    assert old[i].split()[-1] == "-" and old[i + 1].split()[-1] == "-"


def test_prune_deletes_only_new_stroke_files(tmp_path):
    s = tmp_path / "strokes"; s.mkdir()
    (s / "old.npz").write_bytes(b"x"); (tmp_path / "map_a.h5").write_bytes(b"x")
    before = stroke_files(tmp_path)
    (s / "new.npz").write_bytes(b"x"); (s / "w.123.tmp.npz").write_bytes(b"x")
    assert prune_strokes(tmp_path, before) == 1
    assert sorted(p.name for p in s.iterdir()) == ["old.npz", "w.123.tmp.npz"]
    assert (tmp_path / "map_a.h5").exists()


def test_stroke_files_without_folder_is_empty(tmp_path):
    assert stroke_files(tmp_path) == frozenset()


def test_disk_low(tmp_path, monkeypatch):
    from collections import namedtuple
    U = namedtuple("U", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: U(100, 90, 10))
    assert disk_low(tmp_path / "not-yet" / "deeper") == 10
    monkeypatch.setattr(shutil, "disk_usage", lambda p: U(0, 0, MIN_FREE_BYTES))
    assert disk_low(tmp_path) is None


def _strokes(tmp_path):
    s = tmp_path / "cache" / "strokes"
    s.mkdir(parents=True, exist_ok=True)
    (s / "old.npz").write_bytes(b"x")
    return s


def _names(s):
    return sorted(p.name for p in s.iterdir())


def test_finalist_strokes_pruned_after_each_rating(tmp_path):
    s = _strokes(tmp_path)
    seen = []

    def hook(n):
        seen.append(_names(s))
        (s / f"f{n}.npz").write_bytes(b"x")

    assert _run_loss(tmp_path, _lspec(), FakeRate(hook))
    assert seen == [["old.npz"], ["old.npz"]]   # the first rating's file is gone when the second starts
    assert _names(s) == ["old.npz"]


def test_keep_strokes_leaves_files(tmp_path):
    s = _strokes(tmp_path)
    def hook(n):
        (s / f"f{n}.npz").write_bytes(b"x")

    rate = FakeRate(hook)
    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=Fake()), \
            mock.patch("srmapp.bike_search.evaluate_design", side_effect=rate):
        assert run_all(_lspec(), tmp_path, cache_dir=tmp_path / "cache", workers=1, stop=lambda: False,
                       keep_strokes=True)
    assert _names(s) == ["f1.npz", "f2.npz", "old.npz"]


def test_interrupted_finalist_also_prunes(tmp_path):
    s = _strokes(tmp_path)

    def hook(n):
        (s / f"f{n}.npz").write_bytes(b"x")
        return "WorkerCrashed" if n == 1 else None

    assert _run_loss(tmp_path, _lspec(), FakeRate(hook))
    assert any(x["kind"] == "interrupted" for x in _lines(tmp_path))
    assert _names(s) == ["old.npz"]


def test_low_disk_stops_before_the_finalist(tmp_path):
    rate = FakeRate()

    def low(cache_dir):   # the search keys pass; low once the run summary line exists
        f = tmp_path / "search.jsonl"
        return 1 if f.exists() and '"kind": "run"' in f.read_text() else None

    with mock.patch("srmapp.pipeline.evaluate_stage2", side_effect=Fake()), \
            mock.patch("srmapp.bike_search.evaluate_design", side_effect=rate), \
            mock.patch("srmapp.bike_search.disk_low", side_effect=low):
        assert not run_all(_lspec(), tmp_path, cache_dir=tmp_path / "cache", workers=1, stop=lambda: False)
    assert not rate.calls
    assert not any(x["kind"] == "rated" for x in _lines(tmp_path))


def test_search_strokes_pruned_after_the_run_summary(tmp_path):
    s = _strokes(tmp_path)

    def hook(n):
        (s / f"d{n}.npz").write_bytes(b"x")

    assert _run(tmp_path, _bspec(), Fake(hook))
    assert _names(s) == ["old.npz"]


def test_cli_low_disk_message(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("srmapp.bike_search.VOLATILE_ROOT", tmp_path / "volatile")
    monkeypatch.setattr("srmapp.bike_search.disk_low", lambda c: 5 * 2**30)
    with pytest.raises(SystemExit) as e:
        main(["run", str(_spec_file(tmp_path)), str(tmp_path / "out"), "--cache-dir", str(tmp_path / "c")])
    assert "5 GB free" in str(e.value) and "below 60 GB" in str(e.value)


def test_stopped_finalist_strokes_are_pruned_after_the_retry(tmp_path):
    s = _strokes(tmp_path)
    stopped = []

    def hook(n):
        (s / f"f{n}.npz").write_bytes(b"x")
        if n == 1:
            stopped.append(1)

    assert not _run_loss(tmp_path, _lspec(), FakeRate(hook), stop=lambda: bool(stopped))
    assert _names(s) == ["f1.npz", "old.npz"]   # kept for the resume

    def hook2(n):
        (s / f"g{n}.npz").write_bytes(b"x")

    assert _run_loss(tmp_path, _lspec(), FakeRate(hook2))
    assert _names(s) == ["old.npz"]
    assert not (tmp_path / "strokes-before.json").exists()


def test_stopped_search_strokes_are_pruned_after_the_resume(tmp_path):
    s = _strokes(tmp_path)
    stopped = []

    def hook(n):
        (s / f"d{n}.npz").write_bytes(b"x")
        stopped.append(1)

    assert not _run(tmp_path, _bspec(), Fake(hook), stop=lambda: bool(stopped))
    assert len(_names(s)) > 1
    assert _run(tmp_path, _bspec(), Fake())
    assert _names(s) == ["old.npz"]


def test_resume_after_low_disk_rates_and_prunes(tmp_path, monkeypatch):
    s = _strokes(tmp_path)
    f = tmp_path / "search.jsonl"
    monkeypatch.setattr("srmapp.bike_search.disk_low",
                        lambda c: 1 if f.exists() and '"kind": "run"' in f.read_text() else None)
    assert not _run_loss(tmp_path, _lspec(), FakeRate())
    assert srmapp.bike_search.LOW_DISK == [1]
    monkeypatch.setattr("srmapp.bike_search.disk_low", lambda c: None)
    def hook(n):
        (s / f"f{n}.npz").write_bytes(b"x")

    rate = FakeRate(hook)
    assert _run_loss(tmp_path, _lspec(), rate)
    assert len([x for x in _lines(tmp_path) if x["kind"] == "rated"]) == 2
    assert _names(s) == ["old.npz"]


def test_snapshot_of_a_finished_item_is_pruned_first(tmp_path):
    s = _strokes(tmp_path)
    (s / "late.npz").write_bytes(b"x")
    (tmp_path / "strokes-before.json").write_text(json.dumps(
        {"item": "finalist:X", "cache": str((tmp_path / "cache").resolve()), "files": ["old.npz"]}))
    assert _run_loss(tmp_path, _lspec(), FakeRate())
    assert _names(s) == ["old.npz"]


def test_snapshot_of_another_cache_is_ignored(tmp_path):
    s = _strokes(tmp_path)
    (s / "late.npz").write_bytes(b"x")
    (tmp_path / "strokes-before.json").write_text(json.dumps(
        {"item": "finalist:X", "cache": "/elsewhere", "files": ["old.npz"]}))
    assert _run_loss(tmp_path, _lspec(), FakeRate())
    assert _names(s) == ["late.npz", "old.npz"]
