"""Public evidence, without FE caches, attached controllers or pilot dispatch."""

import numpy as np
import pytest

from examples.converter.r48.plan import digest, read, sha
from examples.converter.r54_plot import DEST, table
from examples.converter.r54_report import compare
from srmsil.hil.config import check_encoder_rate, check_isr_rate
from srmsil.scenario import Scenario


def test_pilot_evidence():
    for name, value in read(DEST / "manifest.json")["artifacts"].items():
        assert sha(DEST / name) == value
    data = read(DEST / "results.json")
    windows = data["windows"]
    drift = compare(windows["compare_clamp_100"], windows["compare_clamp_50"])
    assert drift == data["drift"]
    assert (
        drift["peak_a"] <= 1
        and drift["rms_a"] <= 0.5
        and drift["conversion_span_w"] <= 50
    )
    for dt in ("50", "100"):
        a, b = [windows[f"{mode}_{dt}"] for mode in ("sampled_PI", "compare_clamp")]
        assert (
            b["powers_w"]["converted_torque"] > a["powers_w"]["converted_torque"] + 50
        )
        assert all(b["checks"].values())
        p = b["powers_w"]
        assert (
            abs(
                p["terminal"] - p["copper"] - p["stored_change"] - p["converted_torque"]
            )
            <= 5
        )
        assert p["converted_torque"] < 30000
        rows = [r for r in table("power") if r["grid_ns"] == dt]
        for r, w in zip(rows, [a, b], strict=True):
            assert float(r["converted_torque"]) == w["powers_w"]["converted_torque"]
            pulses = [
                float(x["deficit_mwb"])
                for x in table("pulses")
                if x["control"] == r["control"]
                and x["grid_ns"] == dt
                and x["last"] == "True"
            ]
            assert len(pulses) == 4
            assert abs(np.array(pulses)).mean() == pytest.approx(
                float(r["abs_deficit_mwb"])
            )
        assert float(rows[1]["abs_deficit_mwb"]) < float(rows[0]["abs_deficit_mwb"])


def test_frozen_field_comparisons():
    probes = read(DEST / "probes.json")
    assert len(probes) == 260
    for q, row in zip(probes, table("checks"), strict=True):
        p = q["state"]["prediction"]
        fe = q["validation"]["physical"]
        assert digest(p) == row["prediction"]
        assert np.max(abs(np.subtract(p["psi"], fe["psi"]))) == pytest.approx(
            float(row["flux_wb_turn"])
        )
        assert abs(p["nm"] - fe["nm"]) * 18961.8 * np.pi / 30 == pytest.approx(
            float(row["torque_w"])
        )
        assert float(row["torque_w"]) < 250 and float(row["flux_wb_turn"]) < 0.001
        for h in [np.array(r["h"]) for r in [p, fe]]:
            assert np.linalg.eigvalsh(h).min() > 1e-6 and abs(h - h.T).max() <= 1e-11
    for row in table("blocks"):
        assert float(row["max_distance_a"]) <= 1.27 and float(row["timing_ns"]) <= int(
            row["dt"]
        )
        assert abs(float(row["residual_w"])) <= 5 and float(row["min_pivot_h"]) > 1e-6


def test_hil_exclusions_and_current_screen():
    with pytest.raises(ValueError, match="400000"):
        check_encoder_rate(4096, 18961.8)
    check_encoder_rate(1024, 18961.8)
    with pytest.raises(ValueError, match="odd"):
        check_isr_rate(Scenario(pwm_hz=20000, isr_hz=40000))
    for dt in ("100", "50"):
        r = {x["case"]: x for x in table("screen") if x["dt"] == dt}
        for k in ("pilot", "trip_110", "trip_145", "trip_160"):
            assert (
                int(r[k]["changed_phase_steps"])
                == int(r[k]["freewheel_phase_steps"])
                == 0
            )
        assert int(r["trip_90"]["freewheel_phase_steps"]) > 0
        assert int(r["encoder_1024"]["changed_phase_steps"]) > 0
