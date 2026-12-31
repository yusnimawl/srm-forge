"""Logic checks only. No trajectory or FE dispatch."""

import shutil

import numpy as np
import pytest

from examples.converter.r14.run import (
    CFG,
    HERE,
    bridge,
    command,
    current_guard,
    currents,
    guards,
    read,
)


def test_gate_phases_and_paths(tmp_path):
    if not shutil.which("gcc"):
        pytest.skip("needs C compiler")
    lib = bridge(tmp_path)
    for ideal in [0, 1]:
        lib.init(50e-9, ideal)
        for code, expected in enumerate(
            ((-297, -2, -2, 293), (-295, 0, 0, 295))[ideal]
        ):
            for n in range(16):
                for j in range(4):
                    lib.advance(j, code, 0.0, n * 50e-9)
            for j in range(4):
                assert lib.gates(j) == code and lib.candidate(j) == expected


def test_command_and_complementarity():
    a = np.zeros(4)
    for t, expected in [(25, "BCD"), (12.5, "BC"), (0, "BC"), (37.5, "CD")]:
        u, _, _ = command(t * 1e-6, a, a, CFG)
        assert "".join(k for k, x in zip("ABCD", u, strict=True) if x == 1) == expected
    M = 2 * np.eye(4) + 0.2
    desired = np.array([0, 2, 3, 0])
    x, r, _ = currents(M, M @ desired - np.array([3, 0, 0, 4]))
    np.testing.assert_allclose(x, desired)
    np.testing.assert_allclose(r, [3, 0, 0, 4], atol=1e-12)


def test_guard():
    g = guards()
    assert g == read(HERE / "plan.json")
    active = np.array([False, True, True, True])
    x = active * 0.293
    assert current_guard(g, 32, active, x, 1e-6, 0.001 * np.eye(4)) < 1e-12
    for t, y in [(19, x), (50, x), (32, x * 3)]:
        with pytest.raises(ValueError):
            current_guard(g, t, active, y, 1e-6, 0.001 * np.eye(4))
