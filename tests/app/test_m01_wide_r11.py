import numpy as np

from examples.converter.r11.patch import STEP, interpolate


def test_mixed_jet_derivatives():
    a = {
        "tick": 1,
        "amps": [1, 2, 3, 4],
        "vw": 3,
        "psi": [1.0, 2, 3, 4],
        "coenergy": 4.0,
        "mixed": [0.2, 0.4, 0.5, 0.3],
        "h": np.eye(4),
    }
    b = {**a, "tick": 4, "vw": 4, "h": 2 * np.eye(4), "coenergy": 4.04}
    t = 1.35
    i = np.arange(1.0, 5.0) + 0.1
    p = interpolate(a, b, t, i)
    for j, d in enumerate(1e-4 * np.eye(4)):
        x, y = interpolate(a, b, t, i + d), interpolate(a, b, t, i - d)
        assert abs((x["joule"] - y["joule"]) / 2e-4 - p["psi"][j]) < 1e-7
        assert abs((x["psi"] - y["psi"]) / 2e-4 - p["h"][:, j]).max() < 1e-7
    assert (
        abs(
            (
                interpolate(a, b, t + 1e-4, i)["joule"]
                - interpolate(a, b, t - 1e-4, i)["joule"]
            )
            / (2e-4 * STEP)
            - p["nm"]
        )
        < 1e-5
    )
