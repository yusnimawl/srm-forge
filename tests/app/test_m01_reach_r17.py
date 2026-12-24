"""A flux displacement is an input scale only. Never dispatch a field worker."""

import numpy as np
import pytest

from examples.converter.r17.plan import BASE, interpolate, probes, read
from examples.converter.r17.run import PLAN, authorize


def test_flux_offsets():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize({}, None)
    z = read(BASE / "m01-r11/jets.json")
    x = np.array(z["lower"]["amps"])
    for (label, t, i, us), q in zip(probes(), PLAN["states"], strict=True):
        assert q["label"] == label
        np.testing.assert_allclose(q["amps"], i)
        if us:
            y = interpolate(z["lower"], z["upper"], t, x)
            delta = np.subtract(q["prediction"]["psi"], y["psi"])
            np.testing.assert_allclose(
                delta[:3], 0.000293 * us * np.eye(3)["AB".index(label[0])], atol=1e-12
            )
            assert i[3] == 0 and min(i[:3]) > 0


def test_join_is_smooth():
    a, b, c = PLAN["states"][-3:]
    for method in ("prediction", "wide"):
        np.testing.assert_allclose(
            (np.add(a[method]["psi"], c[method]["psi"]) / 2),
            b[method]["psi"],
            atol=1e-12,
        )
        np.testing.assert_allclose(
            np.subtract(c[method]["psi"], a[method]["psi"]) / 0.02,
            np.array(b[method]["h"])[:, 1],
            atol=1e-12,
        )
