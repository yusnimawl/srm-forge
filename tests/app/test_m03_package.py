import json

import pytest

from examples.m03_1.common import OUT, TOTAL, read
from examples.m03_1.identity import validate
from examples.m03_1.run import capacity


@pytest.mark.parametrize("index", [0, 1, 2])
def test_record(index):
    r = read(OUT / "identity.json")["records"][index]
    serialized = json.dumps(r["record"])
    case = validate(json.loads(serialized), r["id"])
    assert case == r["record"]
    assert case["winding"]["fixed"]["turns"] == [47, 46, 60][index]
    assert case["duty"]["bus_voltage_v"] == 300
    for path in [
        "geometry.machine.turns_per_pole",
        "geometry.machine.stack_length",
        "materials.coil",
        "winding.fixed.paths",
        "winding.fixed.strands",
        "winding.connection",
        "limits.resolved_a",
        "converter.phase_current_a",
        "duty.peak_duration_s",
        "map.sha256",
    ]:
        changed = json.loads(serialized)
        x = changed
        *prefix, k = path.split(".")
        for a in prefix:
            x = x[a]
        x[k] = 0
        with pytest.raises(ValueError):
            validate(changed, r["id"])
    case["winding"]["mode"] = "auto"
    with pytest.raises(ValueError, match="Auto"):
        validate(case, r["id"])


def test_budget():
    capacity(TOTAL - 1, 1)
    for args in ((TOTAL, 1), (0, 8501), (-1, 1), (0, 0)):
        with pytest.raises(ValueError):
            capacity(*args)


def test_archived_transmission_regression():
    from examples.m03_1.common import table
    from examples.m03_1.transport import SETS, SHIFT, K, Road, sync, tooth_checks

    rows = table(OUT / "drive/replay.csv")
    assert len(rows) == 42 and any(
        not r["speed10_kmh"] or not r["t50_150_s"] for r in rows
    )
    post = Road().coast(SHIFT)
    pre = SHIFT * 18 * K
    assert pre == pytest.approx(18884.37, abs=0.01)
    assert post == pytest.approx(117.4825, abs=0.0001)
    assert K * post * 14.3 == pytest.approx(14851.2)
    assert K * post * SETS["dog"][0][-1] == pytest.approx(14836.36, abs=0.01)
    assert SETS["planet"][0] == pytest.approx((18, 14.3))
    assert 150 * K * 14.3 == pytest.approx(18961.8)
    assert 150 * K * 15 * 1.01 == pytest.approx(20088.9)
    assert Road().kw(120) == pytest.approx(14.72443, abs=0.0001)
    for t in (0.1, 0.2):
        assert not sync(pre, 14851.2, 0.001, 0.1, t)["feasible_time"]
    result = sync(pre, 14851.2, 0.001, 0.25, 0)
    assert result["energy_j"] == pytest.approx(746, abs=0.1)
    assert result["brake_nm"] == pytest.approx(1.69, abs=0.001)
    assert [r["clear"] for r in tooth_checks()["planet_checks"]] == [
        True,
        True,
        False,
        False,
    ]


def test_no_curve_extrapolation():
    import numpy as np

    from examples.m03_1.transport import acceleration

    assert acceleration(np.array([[6500, 8000], [30, 30]]), "single14.3", 50, 90) == (
        None,
        None,
    )
