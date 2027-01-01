from collections import Counter

import pytest

from examples.m03_1.common import OUT, table
from examples.m03_1.pairs import budget, seal
from examples.m03_1.registration import CASES, DOG
from examples.m03_1.sample import label, manifest


def test_sealed_manifests():
    seal()
    rows = list(manifest())
    assert len(rows) == len({r["parent"] for r in rows}) == 480
    assert {r["id"] for r in table(OUT / "pools/diagnostics.csv")} == {
        r["id"] for r in rows if r["pool"] == "development"
    }
    for pool, n in [("development", 24), ("calibration", 12), ("audit", 60)]:
        saved = table(OUT / "pools" / (pool + ".csv"))
        assert Counter(r["family"] for r in saved) == dict.fromkeys(
            ["6/4", "8/6", "12/8", "16/12", "24/16"], n
        )
        assert saved == [
            {k: str(v) for k, v in r.items()} for r in rows if r["pool"] == pool
        ]
        if pool != "development":
            with pytest.raises(ValueError, match="sealed"):
                label(saved[0])


def test_registered_controls_and_landing():
    assert len(set(CASES)) == 10
    assert [c[0] for c in CASES if c[3] == 1] == ["H", "F"]
    assert DOG in {
        float(r["landing_rpm"])
        for r in table(OUT / "drive/landings.csv")
        if r["gear"] == "dog" and r["delay_s"] == "0.25"
    }


@pytest.mark.parametrize(
    ("spent", "field", "cap"),
    [(18601, 0, 100), (17300, 12001, 2000), (17500, 100, 2201)],
)
def test_reserve_and_retries(spent, field, cap):
    ledger = {
        "spent": spent,
        "receipts": [{"task": "pairs", "seconds": field, "status": "stopped"}],
    }
    with pytest.raises(ValueError, match="study quota"):
        budget(ledger, cap)
    budget(
        {
            "spent": 18600,
            "receipts": [{"task": "pairs", "seconds": 11800, "status": "stopped"}],
        },
        2200,
    )
