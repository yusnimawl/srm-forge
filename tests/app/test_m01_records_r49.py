import numpy as np
import pytest

from examples.converter.r49.report import DEST, PITCH, read


def test_first_measurement_closes():
    rows = read(DEST / "window-1.json")
    for step, r in rows.items():
        assert r["step_ns"] == int(step) and r["start_ns"] == 4 * PITCH
        assert r["end_ns"] == pytest.approx(36 * PITCH)
        assert all(r["checks"].values())
        p = r["powers_w"]
        assert abs(p["converted_torque"] - p["converted_flux"]) < 5
        assert abs(p["net_input"] - p["device"] - p["terminal"]) < 1e-5
        assert p["device"] == pytest.approx(
            sum(sum(x["loss_w"]) for x in r["devices"].values())
        )
        for a, b in [("U", "D1"), ("L", "D2")]:
            np.testing.assert_allclose(
                np.hypot(r["devices"][a]["rms_a"], r["devices"][b]["rms_a"]),
                r["phase"]["rms_a"],
                atol=1e-8,
            )
