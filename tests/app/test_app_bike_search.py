import json
import math
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from srmapp.bike_search import (BikeSpec, DesignLine, RunKey, append_line, design_line, read_lines, repair_tail,
                                requirements_for, run_hash, run_keys, settings_for, summary_line)
from srmcore.model.design import Design, MeshSettings
from srmapp.cooling import CoolingSetup, EndSpray
from srmapp.evaluate import Evaluation
from srmapp.pipeline import SearchResult
from srmapp.thermal import RequirementCheck

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples"))
from bound_share import bike  # noqa: E402

NAN = float("nan")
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
