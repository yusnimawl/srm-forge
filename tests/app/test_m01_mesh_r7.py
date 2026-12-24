"""Saved mesh experiment identities only."""

import numpy as np
import pytest

from examples.converter.r7.run import PLAN, authorize, digest, generate


def test_mesh_pairs():
    assert digest(PLAN) == digest(generate())
    assert [r["tick"] for r in PLAN["states"]] == [42, 131, 112, 164] * 2
    for a, b in zip(PLAN["states"][:4], PLAN["states"][4:], strict=True):
        assert a["grid"] == 888 and b["grid"] == 2496
        for k in ("theta", "amps", "psi", "h", "nm"):
            np.testing.assert_array_equal(a["prediction"][k], b["prediction"][k])
    with pytest.raises(ValueError, match="no test dispatch"):
        authorize({}, None)
