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
