import pytest

import iron_factor as itf
from srmapp.cooling import K_IRON_HI, K_IRON_HI_CONTINUOUS, k_iron_hi

REC = itf.load_record()
CURVES = REC["curves"][REC["chosen"]]
MACHINES = {"kiyota_16p3", "kiyota_15p5"} if REC["chosen"] == "kiyota_only" else None
POINTS = [p for p in REC["points"] if MACHINES is None or p["machine"] in MACHINES]


def test_constants_equal_record():
    assert K_IRON_HI == tuple(map(tuple, CURVES["single"]))
    assert K_IRON_HI_CONTINUOUS == tuple(map(tuple, CURVES["continuous"]))


def test_records_cover_both_modes():
    assert {p["conduction"] for p in POINTS} == {"single pulse", "continuous"}


@pytest.mark.parametrize("p", POINTS, ids=lambda p: f"{p['machine']}-{p['name']}-{p['variant']}")
def test_rated_factor_covers_corrected_ratio(p):
    assert k_iron_hi(p["f_hz"], continuous=p["conduction"] == "continuous") >= p["ratio"]
