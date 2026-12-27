import numpy as np
import pytest

from examples.converter.r30 import run


def test_edge_delays():
    np.testing.assert_allclose(
        run.timing([1, -1, -1, 0.88]), [225000, 225200, 225600, 247200, 253600]
    )


def test_first_rise():
    plan = run.guards()
    H = np.eye(4) * 0.001
    data = {
        "ns": 225600,
        "amps": np.array([0.0, 0.0, 9.0, 50.0]),
        "matrix": H,
        "conducting": H[2:, 2:],
        "pivots": [0.001, 0.001],
        "distance_a": 0.01,
    }
    run.validate(data, plan)
    with pytest.raises(ValueError, match="support"):
        run.validate({**data, "distance_a": 0.04}, plan)
    with pytest.raises(ValueError, match="current"):
        run.validate({**data, "ns": 225650}, plan)
    with pytest.raises(ValueError, match="response"):
        run.validate({**data, "pivots": [0.0, 0.001]}, plan)
