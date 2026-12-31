import numpy as np
import pytest

from examples.converter.r33.replay import compare, expected


def test_inertial_notch():
    edges, blocked = expected(
        np.array([0.9990100785660745, 1.0, -1.0, -1.0]), 425000, np.array([3, 3, 0, 0])
    )
    assert not edges and len(blocked) == 1
    assert 49 < blocked[0][-1] < 50


def test_soft_chop_and_handover():
    edges, blocked = expected(
        np.array([0.88, 1.0, -1.0, -1.0]), 375000, np.array([3, 0, 0, 3])
    )
    assert not blocked
    assert edges == [(375200, 3, 0), (375600, 1, 3), (397200, 0, 1), (403600, 0, 3)]
    assert compare(edges, edges, 50) == [0] * 4
    with pytest.raises(ValueError, match="event mismatch"):
        compare([(375260, 3, 0), *edges[1:]], edges, 50)
    with pytest.raises(ValueError, match="pulse domain"):
        expected(np.array([0.1, 1.0, -1.0, -1.0]), 375000, np.array([3, 0, 0, 3]))
