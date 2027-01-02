from dataclasses import replace

import pytest

from examples.m03_1.audit import preset
from examples.m03_1.common import read, table
from examples.m03_1.r2.cost import DEST, preflight
from examples.m03_1.r2.register import factor, verify_pools
from examples.m03_1.r2.select import selection


def test_registered_ids():
    reserved = verify_pools()
    rows = table(DEST / "intervals.csv")
    assert len(rows) == 200 and sum(r["overlap"] == "True" for r in rows) == 115
    items = read(DEST / "requests.json")
    assert [x["id"] for x in items] == [
        r["id"] for group in selection(rows) for r in group
    ]
    assert len({r["parent"] for r in items}) == len(items)
    assert all(
        r["parent"] not in reserved and r["variant"] not in reserved for r in items
    )


def test_margin_override():
    _, cfg = preset(295)
    for x in (
        cfg,
        replace(cfg, margin=1.6),
        replace(cfg, stack_target_override=1.04),
        replace(cfg, stack_solve=False),
    ):
        assert factor(x) == x.stack_target


def test_no_reset_or_overspend():
    rows = (
        [{"task": "pairs", "seconds": 4034.21}]
        + [{"task": "audit", "seconds": 0}] * 23
        + [{"task": "audit", "seconds": 1254.413, "label": "batch-024-reduce"}]
    )
    data = {"receipts": rows, "spent": 5288.623}
    preflight(data, "r2.field", 2200)
    with pytest.raises(ValueError):
        preflight(data, "r2.field", 2201)
    rows.append({"task": "r2.field", "seconds": 8000})
    with pytest.raises(ValueError):
        preflight(data, "r2.field", 2000)
    with pytest.raises(ValueError):
        preflight({"receipts": rows, "spent": 18600}, "r2.field", 1)
