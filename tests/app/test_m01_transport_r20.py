"""A moving current center needs transport terms in both angular derivatives."""

import numpy as np
import pytest

from examples.converter.r20 import plan
from examples.converter.r20.plan import STEP, Chart, anchors, probes
from examples.converter.static_batch import authorize


def test_transport():
    m = Chart(list(anchors()))
    assert min(m.bound()) > 540
    for _, t, i in probes(m):
        p = m.state(t, i)
        for j, e in enumerate(np.eye(4) * 1e-5):
            a, b = m.state(t, i + e), m.state(t, i - e)
            assert (a["joule"] - b["joule"]) / 2e-5 == pytest.approx(
                p["psi"][j], abs=1e-7
            )
            np.testing.assert_allclose(
                (a["psi"] - b["psi"]) / 2e-5, p["h"][j], atol=1e-7
            )
        s = 1e-5
        torque = (m.state(t + s, i)["joule"] - m.state(t - s, i)["joule"]) / (
            2 * s * STEP
        )
        assert torque == pytest.approx(p["nm"], abs=1e-5)
        assert m.state(t, np.zeros(4))["joule"] == 0
        with pytest.raises(ValueError, match="outside local"):
            m.state(t, i / 2)


def test_identity():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    for q, p in zip(plan.PLAN["states"], plan.generate()["states"], strict=True):
        for k in ("nm", "psi", "h", "joule"):
            np.testing.assert_allclose(
                q["prediction"][k], p["prediction"][k], atol=1e-12
            )
