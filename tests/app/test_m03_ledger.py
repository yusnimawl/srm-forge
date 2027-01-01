"""Regression checks against the complete published production-policy trace."""

from collections import Counter

import pytest

from examples.m03_1.audit import order, terminal
from examples.m03_1.common import OUT, PIN, read, table

DATA = OUT / "audit"


def test_audit_join():
    terminal_rows = table(DATA / "outcomes.csv")
    keys = {(r["run"], r["id"], r["parent"]) for r in terminal_rows}
    assert len(keys) == len(terminal_rows) == 600
    assert keys == {
        (r["run"], r["id"], r["parent"])
        for r in table(DATA / "draws.csv")
        if r["outcome"] == "generated"
    }
    assert keys == {
        (r["run"], r["id"], r["parent"])
        for r in table(DATA / "rules.csv")
        if r["source"] == PIN
    }
    assert all(
        r["empty_cache"] == "map_missing"
        for r in terminal_rows
        if r["terminal"] == "deferred"
    )
    for family in table(DATA / "families.csv"):
        rows = [
            r
            for r in terminal_rows
            if (r["run"], r["family"]) == (family["bus"], family["family"])
        ]
        assert len(rows) == int(family["generated"])
        assert bool(rows) == (float(family["margin_hz"]) >= 0)
        assert sum(
            int(family[k]) for k in ("requested", "rejected", "unknown", "budget")
        ) == len(rows)
    assert read(DATA / "audit.json")["per_run"] == [
        Counter(r["terminal"] for r in terminal_rows if r["run"] == v)
        for v in ("295", "300", "355")
    ]


def test_archived_shortlist():
    rows = table(DATA / "shortlist.csv")
    assert len(rows) == 72 and sum(bool(r["order"]) for r in rows) == 10
    assert all(r["order"] == r["archived_rank"] for r in rows)


@pytest.mark.parametrize(
    "label", ["failure", "stress domain", "quota", "missing", "map"]
)
def test_unresolved_is_never_physical(label):
    assert terminal(label) in (
        "numerical failure",
        "unsupported physics",
        "budget cut",
        "missing input",
        "deferred",
    )


def test_order_with_tie():
    queue = [
        {"family": f, "late": False, "order_kg": 1, "id": i}
        for i, f in enumerate("aabb")
    ]
    assert order(queue, 4, 1, True)[0] == [0, 2]
    assert order(queue, 4, 1, False)[0] == [0, 2, 1, 3]
