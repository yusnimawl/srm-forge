from unittest.mock import patch

import numpy as np
import pytest

from examples.converter.r60.run import ADVANCE, ORIGINAL, SWITCH, old, reference


@pytest.mark.parametrize("dt", [50, 100])
def test_live_handover_reproduces_both_commands(tmp_path, dt):
    from examples.converter.r54 import replay as c

    lib = old.compile_bridge(tmp_path)
    k = SWITCH // dt
    i = np.zeros((k + 400000 // dt, 4))
    g = reference(lib, dt, i)
    baseline = c.recorded(lib, dt, i)
    with patch.object(c, "CASE", ADVANCE):
        new = c.recorded(lib, dt, i)
    assert np.array_equal(g[:k], baseline[:k])
    assert np.array_equal(g[k:], new[k:])
    assert np.count_nonzero(g[k:] != baseline[k:]) > 0
    i[k - 1, 0] = ORIGINAL.limit
    with pytest.raises(ValueError, match="handover"):
        reference(lib, dt, i)
