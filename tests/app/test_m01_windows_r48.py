import json
from math import pi, sqrt

import numpy as np
import pytest

from examples.converter.r48.windows import measure


def _trace(step=50):
    gates = np.zeros((3, 4), dtype=int)
    gates[:, 0] = [3, 1, 0]
    amps = np.zeros((4, 4))
    amps[:, 0] = [0, 2, 4, 6]
    flux = amps * 0.5e-6
    torque = np.array([0, 1, 2, 3], dtype=float)
    stored = torque * 2e-6
    return {
        "ns": step * np.arange(1, 4),
        "amps": amps[1:],
        "prior_amps": amps[:-1],
        "gates": gates,
        "voltage": np.choose(gates, [-297, -2, 0, 293]),
        "nm": torque[1:],
        "prior_nm": torque[:-1],
        "flux": flux[1:],
        "prior_flux": flux[:-1],
        "stored_j": stored[1:],
        "prior_stored_j": stored[:-1],
    }


@pytest.mark.parametrize("step", (50, 100, 200))
def test_fractional_window_measures_current_work_and_each_device(step, tmp_path):
    trace = _trace(step)
    path = tmp_path / "trace.npz"
    np.savez(path, **trace)
    with np.load(path) as dense:
        result = measure(iter([dense]), step / 2, step * 2.5)
    json.dumps(result, allow_nan=False)
    duration = 2 * step * 1e-9
    omega = 18961.8 * pi / 30
    resistance = 0.08641005838099879
    on, freewheel, returned = np.array([0.75, 3, 2.25]) * step * 1e-9
    assert result["duration_s"] == pytest.approx(duration)
    assert result["phase"] == {
        "min_a": [1.0, 0.0, 0.0, 0.0],
        "min_ns": [step / 2] * 4,
        "peak_a": [5.0, 0.0, 0.0, 0.0],
        "peak_ns": [step * 2.5, step / 2, step / 2, step / 2],
        "rms_a": [pytest.approx(sqrt(31 / 3)), 0.0, 0.0, 0.0],
    }
    assert result["torque"] == {
        "min_nm": 0.5,
        "min_ns": step / 2,
        "max_nm": 2.5,
        "max_ns": step * 2.5,
        "mean_nm": pytest.approx(1.5),
    }
    assert result["energies_j"] == pytest.approx(
        {
            "incoming": 295 * on,
            "returned": 295 * returned,
            "net_input": 295 * (on - returned),
            "terminal": 293 * on - 2 * freewheel - 297 * returned,
            "device": 2 * (on + freewheel + returned),
            "copper": resistance * duration * 31 / 3,
            "converted_torque": duration * omega * 1.5,
            "flux_work": 6e-6,
            "stored_change": 4e-6,
            "converted_flux": 2e-6,
        }
    )
    expected = {
        "U": (0.5, on, 2, sqrt(7 / 12)),
        "L": (1.5, on + freewheel, 4, sqrt(21 / 4)),
        "D1": (1.5, freewheel + returned, 5, sqrt(39 / 4)),
        "D2": (0.5, returned, 5, sqrt(61 / 12)),
    }
    for device, (conduct, charge, peak, rms) in expected.items():
        assert result["devices"][device] == {
            "conduction_s": [pytest.approx(conduct * step * 1e-9), 0.0, 0.0, 0.0],
            "charge_c": [pytest.approx(charge), 0.0, 0.0, 0.0],
            "loss_j": [pytest.approx(charge), 0.0, 0.0, 0.0],
            "loss_w": [pytest.approx(charge / duration), 0.0, 0.0, 0.0],
            "peak_a": [peak, 0.0, 0.0, 0.0],
            "rms_a": [pytest.approx(rms), 0.0, 0.0, 0.0],
        }
    assert result["checks"] == {
        "bridge": True,
        "energy": False,
        "gate_sequence": None,
        "timing": None,
    }
    assert result["gates"] == {
        "first": [3, 0, 0, 0],
        "last": [0, 0, 0, 0],
        "effective": [[step, 0, 1], [2 * step, 0, 0]],
        "errors_ns": None,
        "max_delay_ns": None,
    }


def test_energy_closure_and_timing_with_a_singleton_chunk():
    step = 200
    trace = _trace(step)
    trace["gates"][:, 0] = [0, 3, 3]
    trace["voltage"][:, 0] = [-297, 293, 293]
    trace["amps"][:, 0] = trace["prior_amps"][:, 0] = 5
    trace["nm"][:] = trace["prior_nm"][:] = 0.5
    terminal_w = 293 * 5
    copper_w = 0.08641005838099879 * 5**2
    torque_w = 0.5 * 18961.8 * pi / 30
    # Define continuous flux and stored energy from the two balances.
    flux_delta = (trace["voltage"][:, 0] * 5 - copper_w) * step * 1e-9
    flux_nodes = np.r_[0, np.cumsum(flux_delta / 5)]
    trace["flux"][:, 0] = flux_nodes[1:]
    trace["prior_flux"][:, 0] = flux_nodes[:-1]
    stored = np.r_[0, np.cumsum(flux_delta - torque_w * step * 1e-9)]
    trace["stored_j"], trace["prior_stored_j"] = stored[1:], stored[:-1]
    head = {key: arr[:1] for key, arr in trace.items()}
    tail = {key: arr[1:] for key, arr in trace.items()}
    head["expected"] = [[50, 0, 3]]
    tail["expected"] = []
    result = measure((head, tail), step, 2.5 * step)
    assert result["closure_w"] == pytest.approx(
        dict.fromkeys(("bridge", "electrical", "magnetic", "total"), 0), abs=1e-10
    )
    assert result["powers_w"]["terminal"] == pytest.approx(terminal_w)
    assert result["powers_w"]["converted_flux"] == pytest.approx(torque_w)
    assert result["checks"] == {
        "bridge": True,
        "energy": True,
        "gate_sequence": True,
        "timing": False,
    }
    assert result["gates"]["max_delay_ns"] == 150
    assert result["gates"]["first"] == [3, 0, 0, 0]
    head["expected"] = [[100, 0, 3]]
    assert measure((head, tail), step, 2.5 * step)["checks"]["timing"]
    head["expected"] = [[100, 1, 3]]
    assert not measure((head, tail), step, 2.5 * step)["checks"]["gate_sequence"]


@pytest.mark.parametrize(
    ("key", "index", "value", "error"),
    [
        ("ns", 2, 151, "endpoints"),
        ("gates", (1, 0), 2, "gate code"),
        ("voltage", (1, 0), 293, "candidate voltage"),
        ("prior_amps", (1, 0), 9, "discontinuous amps"),
    ],
)
def test_invalid_dense_traces_fail_before_reporting(key, index, value, error):
    trace = _trace()
    trace[key] = trace[key].copy()
    trace[key][index] = value
    with pytest.raises(ValueError, match=error):
        measure([trace], 25, 125)


def test_invalid_window_does_not_extrapolate_or_double_count():
    trace = _trace()
    with pytest.raises(ValueError, match="outside"):
        measure([trace], 25, 150.5)
    with pytest.raises(ValueError, match="endpoints"):
        measure([trace, trace], 25, 125)
