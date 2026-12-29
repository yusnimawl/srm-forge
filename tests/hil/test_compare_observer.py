"""Exhaustive host SIL checks, including the first transition after wrap."""

import ctypes as c
import subprocess
from pathlib import Path

import numpy as np
import pytest

from examples.converter.r54_screen import options


class Observer(c.Structure):
    _fields_ = [
        ("count", c.c_uint16 * 48),
        ("mask", c.c_uint8 * 48),
        *((k, c.c_uint) for k in ["cursor", "active", "clamped", "fault"]),
    ]


@pytest.fixture
def model(tmp_path):
    source = Path(__file__).parents[2] / "examples/converter/observer/compare.c"
    out = tmp_path / "compare.so"
    subprocess.run(
        [
            "gcc",
            "-std=c11",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-shared",
            "-fPIC",
            source,
            "-o",
            out,
        ],
        check=True,
    )
    lib = c.CDLL(str(out))
    state = Observer()
    assert lib.obs_init(c.byref(state), 189618)
    return lib, state


def test_two_revolutions(model):
    lib, state = model
    cfg = dict(options())["encoder_1024"]
    angle = (6 * np.arange(1024)[:, None] / 1024 - np.arange(4) / 4) % 1 * 60
    masks = ((angle >= cfg.on) & (angle < cfg.off)) @ np.array([1, 2, 4, 8])
    edges = np.flatnonzero(masks != np.roll(masks, 1))
    assert list(state.count) == list(edges)
    assert np.diff(edges).min() == 2
    for n in range(2048):
        k = n % 1024
        assert lib.obs_enabled(k) == masks[k]
        if k in edges:
            assert lib.obs_due(c.byref(state), k, 0) == 1
            assert state.active == masks[k]
    assert state.cursor == 0 and not state.fault


@pytest.mark.parametrize("offset,reverse", [(1, 0), (0, 1)])
def test_bad_event_latches_off(model, offset, reverse):
    lib, state = model
    assert not lib.obs_due(c.byref(state), state.count[0] + offset, reverse)
    assert not lib.obs_due(c.byref(state), state.count[0], 0)
    assert state.fault and not state.active


def test_trip_recovery_and_hard_stop(model):
    lib, s = model
    assert lib.obs_due(c.byref(s), s.count[0], 0)

    def gate(ma, valid=1):
        return lib.obs_current(c.byref(s), (c.c_int32 * 4)(*[ma] * 4), valid)

    assert gate(125289) == gate(124290) > 0
    assert 0 < gate(125290) == gate(124291) < gate(124290)
    assert gate(170000) == gate(0) == 0 and s.fault
    assert lib.obs_init(c.byref(s), 189618)
    assert not gate(0, 0) and s.fault
    assert not lib.obs_init(c.byref(s), 200000)
