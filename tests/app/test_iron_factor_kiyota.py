import json
from pathlib import Path

import pytest

from srmapp.cooling import k_iron_hi

DATA = Path(__file__).resolve().parents[2] / "docs" / "validation"
ROWS = [(f.name, p["name"], v, p["f_elec_hz"], c["conduction"], c["ratio_measured_over_model"])
        for f in sorted(DATA.glob("kiyota_grid_*.json")) for p in json.loads(f.read_text())["points"]
        for v in ("torque", "current") if (c := p.get(v))]


def test_records_exist():
    assert {r[4] for r in ROWS} == {"single pulse", "continuous"}


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r[0]}-{r[1]}-{r[2]}")
def test_rated_factor_covers_measured_ratio(row):
    _, _, _, f, conduction, ratio = row
    assert k_iron_hi(f, continuous=conduction == "continuous") >= ratio
