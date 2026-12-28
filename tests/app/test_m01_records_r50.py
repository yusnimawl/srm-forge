"""Offline zero-offset evidence. No cache access, bridge, or solver."""

import numpy as np
import pytest

from examples.converter.r48.plan import BASE, PITCH, PRIOR, read
from examples.converter.r50.iron import DEST, curl
from examples.converter.r50.report import compare, forecast, ledger, table


def records():
    return [read(BASE / "m01-r49/window-1.json"), read(DEST / "window-2.json")]


def test_field_gradient_in_material_frame():
    xy = np.array([[[2, 3], [1, -2], [4, 5]], [[2, 0], [2, 2], [1, 2]]])
    np.testing.assert_allclose(curl(xy, xy @ [2, 7] + 9), [[7, -2], [7, -2]])


@pytest.mark.parametrize("step", ["50", "100"])
def test_agreement_in_power_does_not_certify_settling(step):
    x, y = [r[step] for r in records()]
    assert x["end_ns"] == pytest.approx(y["start_ns"])
    assert x["start_ns"] == 4 * PITCH and y["end_ns"] == pytest.approx(68 * PITCH)
    diff = {r["part"]: r for r in compare(step, x, y)}
    assert diff["phase"]["power_difference_w"] < 50
    assert not diff["phase"]["rms_a_pass"] and diff["phase"]["rms_a_phase"] == "B"
    assert all(diff[k]["pass"] for k in ["U", "L"])
    assert not diff["D2"]["peak_a_pass"] and diff["D2"]["peak_a_phase"] == "D"
    assert not any(diff[k]["rms_a_pass"] for k in ["D1", "D2"])


def test_both_grids_reconcile_and_each_device_peak_is_recovered():
    data = records()
    peaks = table("peaks.csv")
    assert (
        len({(x["window"], x["device"], x["phase"]) for x in peaks}) == len(peaks) == 32
    )
    for i, v in enumerate(data, 1):
        assert all(x["pass"] for x in compare("grid", v["50"], v["100"]))
        for x in peaks:
            if int(x["window"]) == i:
                d = v["50"]["devices"][x["device"]]
                assert float(x["peak_a"]) == pytest.approx(
                    d["peak_a"]["ABCD".index(x["phase"])]
                )
                assert v["50"]["start_ns"] <= float(x["ns"]) <= v["50"]["end_ns"]
        for r in v.values():
            assert all(r["checks"].values()) and r["gates"]["max_delay_ns"] <= 100
            t = r["powers_w"]
            assert (
                abs(
                    t["net_input"]
                    - t["device"]
                    - t["copper"]
                    - t["stored_change"]
                    - t["converted_torque"]
                )
                < 0.003
            )
            for a, b in [("L", "D2"), ("U", "D1")]:
                np.testing.assert_allclose(
                    np.hypot(r["devices"][a]["rms_a"], r["devices"][b]["rms_a"]),
                    r["phase"]["rms_a"],
                    atol=1e-8,
                )


def test_conditional_shaft_with_no_second_dc_or_bridge_debit():
    for r in ledger(records()):
        assert 9400 < r["adjusted_w"] < r["nominal_w"] < r["converted_w"] < 10000
        assert r["adjusted_w"] == pytest.approx(
            r["converted_w"] - r["iron_w"] - r["drag_w"] - r["laser_delta_w"]
        )
        assert 5.38 < r["max_rms_a_mm2"] < 5.39


def test_no_failed_proposal_or_missing_block_is_counted():
    rows = table("blocks.csv")
    assert [int(r["block"]) for r in rows] == list(range(33))
    assert sum(int(r["probes"]) for r in rows) == 4923
    assert sum(int(r["cold"]) for r in rows) == 6
    assert [
        int(r["block"])
        for r in rows
        if r["rejected_a"] and float(r["rejected_a"]) > 1.27
    ] == [4, 14, 20, 25]
    for r in rows:
        assert float(r["min_eigen_uh"]) > 1 and float(r["symmetry_h"]) <= 1e-11
        assert (
            float(r["flux_wb_turn"]) <= 0.001 and float(r["torque_equivalent_w"]) <= 250
        )
        assert all(float(r[f"distance_{step}_a"]) <= 1.27 for step in [50, 100])


def test_forecast_keeps_sunk_cost_and_prices_all_four_extensions():
    cost = {(r["pitches_per_window"], r["scenario"]): r for r in forecast()}
    for scenario in ["observed", "slowest_block"]:
        short, long = [cost[n, scenario] for n in [32, 42]]
        assert short["spent_s"] == pytest.approx(PRIOR + 33959.05 + 58.66)
        assert short["additional_pitches"] == 204 and long["additional_pitches"] == 284
        assert short["cumulative_s"] < 180000 < long["cumulative_s"]
