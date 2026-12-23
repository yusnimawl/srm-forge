"""Local patch checks and synthetic dispatch guards only."""

import numpy as np
import pytest

from examples.converter.r6.model import STEP, Patch, certificate
from examples.converter.r6.run import PLAN, authorize, batch, digest, read


def test_patch_limits():
    c = certificate()
    assert c["min_uh"] > 1 and 8 < c["min_nm"] <= c["max_nm"] < 10
    m = Patch()
    for tick, i in [(34.99, m.ends[0]), (35, m.ends[1] + 0.001), (36.01, m.ends[1])]:
        with pytest.raises(ValueError):
            m.state(tick, i)
    for q in PLAN["states"]:
        assert digest(q["prediction"]) == q["sha256"]


def test_derivatives():
    m = Patch()
    for f in [0.05, 0.25, 0.5, 0.75, 0.95]:
        i = m.ends[0] + f * m.d
        for t in [35.1, 35.5, 35.9]:
            _, p, h, tau = m.state(t, i)
            dt = 1e-4
            assert (
                abs(
                    (m.state(t + dt, i)[0] - m.state(t - dt, i)[0]) / (2 * dt * STEP)
                    - tau
                )
                < 1e-5
            )
            for j, d in enumerate(np.eye(4) * 1e-4):
                a, b = m._jet(t, i + d), m._jet(t, i - d)
                assert abs((a[0] - b[0]) / 2e-4 - p[j]) < 1e-7
                assert abs((a[1] - b[1]) / 2e-4 - h[:, j]).max() < 1e-7


def test_reservation(tmp_path):
    with pytest.raises(ValueError, match="test dispatch"):
        authorize({}, None)

    def trigger(q, guard):
        assert read(tmp_path / "ledger.json")[-1]["id"] == digest(q)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        batch(tmp_path, PLAN, trigger, lambda: None)
    assert read(tmp_path / "status.json")["attempts"] == 1
    with pytest.raises(ValueError, match="no restart"):
        batch(tmp_path, PLAN, trigger, lambda: None)
