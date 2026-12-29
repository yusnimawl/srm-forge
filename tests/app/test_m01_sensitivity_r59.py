"""A fixed linear inductor cannot convert energy for any pulse perturbation."""

import numpy as np
import pytest

from examples.converter.r59.screen import gradient


def test_stored_energy_is_not_converted_power():
    x = np.arange(30)
    g = np.tile(np.where((x >= 5) & (x < 20), 3, 0)[:, None], (1, 4))
    H = np.eye(4) * 0.001 + np.ones((4, 4)) * 0.0001
    current = np.tile((2 + np.sin(x))[:, None], (1, 4))
    old = np.roll(current, 1, axis=0)
    t = {
        "ns": x * 50,
        "gates": g,
        "matrix": np.tile(H[None], (len(x), 1, 1)),
        "amps": current,
        "prior_amps": old,
        "flux": current @ H,
        "prior_flux": old @ H,
    }
    c, s, _, edges = gradient(t, 100, 1250, 50)
    assert np.all(edges == 1) and np.all(abs(c) < 1e-7) and np.all(abs(s) > 1)
    g[7, 0] = 1
    with pytest.raises(ValueError, match="unchopped"):
        gradient(t, 100, 1250, 50)
