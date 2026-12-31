import json
import shutil

import pytest

from examples.converter.r63.check import HERE, digest, registration
from examples.converter.r63.verdict import OUT, decision, read, table


def test_converged_windows_do_not_certify_hardware():
    assert digest(registration()) == digest(read(HERE / "plan.json"))
    verdict = decision(OUT)
    assert verdict == read(OUT / "verdict.json")
    assert verdict["minimum_observed_margin_w"] == pytest.approx(6235.49, abs=0.01)
    assert verdict["conservative_physical_lower_bound_w"] is None
    assert verdict["physical_verdict"] == "unresolved"
    assert verdict["encoder"]["missed_100ns_1024"] == 768
    assert verdict["encoder"]["timer_error_max_ns"] < 5
    assert len(table(OUT, "devices")) == 64
    assert (
        max(
            float(r["rms_a"])
            for r in table(OUT, "devices")
            if r["device"] in ("U", "L")
        )
        < 77.15
    )
    assert len(table(OUT, "offsets")) == 8
    for r in table(OUT, "offsets"):
        assert float(r["max_voltage_delta"]) == int(r["unequal"]) == 0
    assert (
        len(
            [
                r
                for r in table(OUT, "checks")
                if r["study"] == "occupied" and r["verdict"] == "pass"
            ]
        )
        == 81
    )


def test_link_and_signed_power_paths():
    for p in table(OUT, "power"):
        x = {k: float(v) for k, v in p.items()}
        assert x["net_input"] == pytest.approx(x["mean_a"] * 295)
        assert x["net_input"] == pytest.approx(x["incoming"] - x["returned"])
        assert x["terminal"] == pytest.approx(x["net_input"] - x["device"])
        assert x["terminal"] - x["copper"] - x["stored_change"] == pytest.approx(
            x["converted_torque"], abs=0.01
        )
        assert x["converted_flux"] == pytest.approx(x["flux_work"] - x["stored_change"])
        assert x["capacitor_rms_a"] ** 2 == pytest.approx(
            x["rms_a"] ** 2 - x["mean_a"] ** 2
        )


def test_reject_device_drift_even_if_shaft_still_high(tmp_path):
    w = read(OUT / "settled.json")
    w["windows"][0]["fine"]["devices"]["D1"]["peak_a"][2] += 2.0
    (tmp_path / "settled.json").write_text(json.dumps(w))
    shutil.copy(OUT / "refinement.json", tmp_path)
    with pytest.raises(ValueError, match="convergence"):
        decision(tmp_path)
