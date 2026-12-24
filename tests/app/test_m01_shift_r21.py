"""Check the CD selection step without evaluating an unsupported chart state."""

import numpy as np
import pytest

from examples.converter.r21 import plan
from examples.converter.static_batch import authorize


def test_placement():
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize(plan, {}, None)
    for a, q in zip(list(plan.anchors())[-2:], plan.generate()["states"], strict=True):
        residual = q["target_cd"] - a["psi"][2:]
        shift = np.subtract(q["amps"], a["amps"])
        np.testing.assert_allclose(shift[:2], 0)
        np.testing.assert_allclose((np.array(a["h"]) @ shift)[2:], residual, atol=1e-12)
        assert 2 < np.linalg.norm(shift) < 9
