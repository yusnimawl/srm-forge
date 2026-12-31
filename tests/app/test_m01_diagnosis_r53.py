"""Public evidence cross-checks. Never re-evaluate a field."""

import shutil

import numpy as np
import pytest

from examples.converter.r48.plan import read
from examples.converter.r53.control import cases
from examples.converter.r53.report import (
    DEST,
    forecast,
    interactions,
    power,
    replay_public,
    table,
)


def test_gap_explains_each_published_shaft_difference():
    a, b = list(power())
    assert a["total_gap_w"] == pytest.approx(25349.008054)
    assert b["total_gap_w"] == pytest.approx(25392.577475)
    for x in (a, b):
        assert sum(
            v for k, v in x.items() if k not in ["window", "total_gap_w"]
        ) == pytest.approx(x["total_gap_w"], abs=1e-6)
    for t in table("signed.csv"):
        assert -160 < float(t["negative_w"]) < -155


def test_linkage_all_phases_and_grids():
    for grid in (50, 100):
        rows = table(f"linkage-{grid}.csv")
        assert len(rows) == 252
        for x in rows:
            assert sum(
                float(x[k])
                for k in [
                    "start_gap",
                    "return_state",
                    "freewheel",
                    "drops",
                    "ideal_curtailment",
                    "resistance",
                    "open_and_grid",
                ]
            ) == pytest.approx(float(x["end_gap"]), abs=1e-7)
    for x in read(DEST / "ideal.json")["paths"].values():
        assert min(x["on_r_mwb"]) > 0


def test_gate_reproduction_and_clock_controls():
    t = table("screen.csv")
    assert sum(int(x["verified_gate_values"]) for x in t) == 4140000
    for track in ["observed", "ideal720"]:
        x = {
            r["case"]: float(r["shortfall_mwb"])
            for r in t
            if r["track"] == track and r["grid_ns"] == "50"
        }
        assert x.keys() == dict(cases()).keys()
        assert x["adc_80000"] == x["frozen"]
        assert x["predict_single"] < x["predict"] < x["frozen"]
        assert x["single"] == x["factor_1101"]
        assert x["pwm_100000"] > x["frozen"]
    assert len(list(interactions(t))) == 48


@pytest.mark.skipif(shutil.which("gcc") is None, reason="native diagnostic")
def test_voltage_screen_from_only_published_currents():
    x = replay_public("compare_clamp")
    assert x["shortfall_mwb"] == pytest.approx(6.1737504764, abs=1e-6)
    assert x["prescribed_on_w"] == pytest.approx(47882.9662, abs=0.1)


def test_static_accuracy_and_guarded_forecast():
    data = table("profile.csv")
    assert len(data) == 48
    for label in ["baseline", "combined"]:
        g = [r for r in data if r["mode"] == label]
        assert sum(int(x["iterations"]) for x in g) == 326
        for key, limit in read(
            DEST.parents[4] / "examples/converter/r52/controls.json"
        )["limits"].items():
            assert max(float(r[key]) for r in g) < limit
    x = {
        r["mode"]: r
        for r in forecast()
        if r["pitches"] == 42 and r["pace"] == "slowest_block"
    }
    assert x["projected"]["cumulative_s"] < 180000 < x["half_transfer"]["cumulative_s"]
    assert np.isclose(x["unchanged"]["charged_s"], 38540.71267343609)
