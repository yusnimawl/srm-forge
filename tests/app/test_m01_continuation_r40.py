import numpy as np
import pytest

from examples.converter.r14.bridge import bridge
from examples.converter.r40 import replay


@pytest.mark.parametrize("ns", [200, 100, 50])
def test_each_grid_replays_its_own_prefix(tmp_path, ns):
    saved = replay.read(replay.BASE / f"m01-r36/result-{ns}.json")
    sample = saved["samples"][-1]
    last, duty, z, gates = replay.prefix(ns, bridge(tmp_path))
    assert last == saved["snapshots"][-1]
    assert last["ns"] == replay.START
    np.testing.assert_array_equal(duty, sample["request"])
    np.testing.assert_array_equal(z, sample["integrator"])
    np.testing.assert_array_equal(gates, last["gates"])


@pytest.mark.parametrize(
    ("record", "error"), [("samples", "prefix sample"), ("effective", "prefix events")]
)
def test_prefix_rejects_changed_history(tmp_path, monkeypatch, record, error):
    saved = replay.read(replay.BASE / "m01-r36/result-50.json")
    if record == "samples":
        saved["samples"][1]["amps"][0] += 1
    else:
        saved["effective"].pop()
    monkeypatch.setattr(replay, "read", lambda _: saved)
    with pytest.raises(ValueError, match=error):
        replay.prefix(50, bridge(tmp_path))
